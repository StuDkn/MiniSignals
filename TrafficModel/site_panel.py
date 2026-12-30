"""The Buildings page of the Traffic Model window: where the drawing is on the map, the map itself, and putting real buildings in the drawing."""
import math
import threading
import tkinter as tk
import traceback

import buildings as B
from __main__ import BG, DIM, FG, FONT, ON, TILE, Tile

REACHES = (50, 100, 150, 250)          # metres from the junction
WIDE = 350                             # metres of map to look for the same places on


class Site:
    def __init__(self, app):
        self.app, self.reach = app, 100
        self.forget()

    def forget(self):
        self.key = self.houses = self.fit = self.at = None       # the drawing they are for, what was found, and the middle of the map
        self.roads, self.shift, self.byhand = [], None, False
        self.pairs, self.half = [], None                         # places matched: (drawing, map); one chosen on the map only
        self.busy, self.run, self.text, self.view, self.c, self.done = "", 0, "", None, None, set()

    def middle(self):
        """The middle of the junctions, in the drawing's metres."""
        m = self.app.view
        ps = [j["pos"] for j in m.kind("junc")] or [a["pts"][0] for a in m.kind("arm")]
        return (sum(p[0] for p in ps) / len(ps) / m.S, sum(p[1] for p in ps) / len(ps) / m.S)

    def starts(self):
        m = self.app.view
        return [(p[0] / m.S, p[1] / m.S) for p in [j["pos"] for j in m.kind("junc")] + [a["pts"][0] for a in m.kind("arm")]]

    # -- the page
    def build(self):
        a, m = self.app, self.app.view
        key = a.doc
        if key != self.key:
            self.forget()
            self.key = key
        if not m.kind("arm"):
            return a.title("Buildings: draw some arms first, so that it knows where to look.")
        fit, byhand = B.placed(m)
        if (fit and fit.keep()) != (self.fit and self.fit.keep()):
            self.houses, self.at, self.pairs, self.half, self.view = None, None, [], None, None
        self.fit, self.byhand = fit, byhand
        if fit is None:
            a.title("The drawing is not in Ordnance Survey coordinates, so match two places." if self.at is None else self.steps())
            r = a.row()
            f = tk.Frame(r, bg=BG)
            f.pack(side="left", padx=(0, 6))
            tk.Label(f, text="Postcode, grid reference, or latitude and longitude", bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w")
            e = tk.Entry(f, width=30, bg="#15181d", fg=FG, insertbackground=FG, relief="flat", font=(FONT, 11))
            e.insert(0, self.text)
            e.pack(ipady=4)
            e.bind("<KeyRelease>", lambda _: setattr(self, "text", e.get()))
            e.bind("<Return>", lambda _: self.look(e.get()))
            Tile(r, "find", "Find it", "Show the roads and buildings there. Only the place you typed is sent.", lambda: self.look(e.get()), w=62, h=62).pack(side="left", padx=2)
            if self.pairs or self.half:
                Tile(r, "undo", "Start again", "Forget the places matched so far", self.again, w=72, h=62).pack(side="left", padx=2)
        else:
            near = self.near()
            new = [h for h in near if h["id"] not in self.done]
            a.title("Buildings: press Find to look for those round the junction." if self.houses is None else
                    "%d building%s within %d m%s. %s" % (len(near), "" if len(near) == 1 else "s", self.reach, ", %d of them in the drawing already" % (len(near) - len(new)) if len(new) < len(near) else "", tally(near)))
            r = a.row()
            g = a.group(r, "How far from the junction")
            for n in REACHES:
                Tile(g, None, "%d m" % n, "", lambda n=n: self.far(n), w=48, h=42, on=n == self.reach,
                     paint=lambda c, w, h, n=n: c.create_oval(w / 2 - n / 25 - 2, h / 2 - n / 25 - 2, w / 2 + n / 25 + 2, h / 2 + n / 25 + 2, outline="#4fd1d9", width=2)).pack(side="left", padx=1)
            Tile(r, "find", "Find", "Ask OpenStreetMap for the outlines and the Environment Agency for the heights. Only the area is sent.", self.look, w=62, h=62).pack(side="left", padx=2)
            if new:
                Tile(r, "buildings", "Add %d" % len(new), "Put them in the drawing on the layer %s. One Undo takes them out." % B.LAYER, lambda: self.add(new), w=62, h=62).pack(side="left", padx=2)
            if byhand:
                Tile(r, "undo", "Match again", "Forget where the drawing is on the map, and match two places again", self.unplace, w=76, h=62).pack(side="left", padx=2)
        if self.busy:
            tk.Label(a.panel, text=self.busy, bg=BG, fg="#ffe98a", font=(FONT, 10)).pack(anchor="w", pady=4)
        tk.Label(a.panel, text=B.CREDIT, bg=BG, fg=DIM, font=(FONT, 7)).pack(side="bottom", anchor="w")
        if self.at:
            self.map()

    def steps(self):
        n = len(self.pairs) + 1
        if self.half:
            return "Place %d: now click the same place in the drawing, in CADCraft." % n
        return "Place %d of 2: click something on the map that is in your drawing too, such as the corner of a building.%s" % (n, "" if n == 1 else " Choose one well away from the first.")

    def again(self):
        self.pairs, self.half = [], None
        self.app.pick and self.app.stop()
        self.fresh()

    def fresh(self):
        self.app.built = None
        self.app.show()

    def far(self, n):
        old, self.reach = self.reach, n
        if self.houses is not None and n > old and n > self.got:
            return self.look()
        self.view = None
        self.fresh()

    def near(self):
        if not self.houses or not self.fit:
            return []
        ps = [self.fit.grid(p) for p in self.starts()]
        return [h for h in self.houses if min(math.dist(p, v) for p in ps for v in h["ring"]) <= self.reach]

    # -- asking the services, out of the window's way
    def look(self, text=None):
        if self.busy:
            return
        fit, byhand, reach, mid = self.fit, self.byhand, self.reach, self.middle()
        spread = max(math.dist(mid, p) for p in self.starts())
        self.run += 1
        run, app = self.run, self.app

        def end(what, *a):
            if run != self.run:
                return
            self.busy = ""
            what(*a)
            self.fresh()

        def go():
            try:
                if fit is None:
                    e, n = B.find(text)
                    houses, roads = B.outlines(e, n, WIDE)
                    if not houses and not roads:
                        raise B.Trouble("There is nothing on the map there.")
                    return app.post(end, self.found, (e, n), houses, roads, None, WIDE, set())
                e, n = fit.grid(mid)
                houses, roads = B.outlines(e, n, reach + spread + 30)
                hs = B.Heights(e, n, reach + spread + 90)
                shift = B.align(houses, hs)
                B.measure(houses, hs, shift)
                if not byhand and shift:                         # the drawing is on the true grid, so put the map there too
                    for h in houses:
                        h["ring"] = [(x + shift[0], y + shift[1]) for x, y in h["ring"]]
                    roads = [(k, [(x + shift[0], y + shift[1]) for x, y in p]) for k, p in roads]
                app.job(lambda: app.post(end, self.found, (e, n), houses, roads, shift, reach, {d[3] for d in B.drawn(app.cad)}), "", lambda ok: ok or app.post(end, lambda: None))
            except B.Trouble as x:
                app.post(end, app.message, str(x), True)
            except Exception as x:
                traceback.print_exc()
                app.post(end, app.message, "The buildings could not be found: %s" % x, True)
        self.busy = "Looking at the map..."
        app.message("")
        self.fresh()
        threading.Thread(target=go, daemon=True).start()

    def found(self, at, houses, roads, shift, reach, done):
        self.at, self.houses, self.roads, self.shift, self.got, self.done, self.view = at, houses, roads, shift, reach, done, None
        if self.fit and not self.near():
            self.app.message("No buildings are mapped within %d m." % self.reach)
        elif self.fit and not self.byhand and not shift:
            self.app.message("There was too little to line the map up with, so the buildings may be a few metres out.")

    def add(self, houses):
        app, fit, S = self.app, self.fit, self.app.view.S

        def go():
            if app.cad.state()["busy"]:
                app.cad.stop_pick()
            have = {d[3] for d in B.drawn(app.cad)}
            B.draw(app.cad, [h for h in houses if h["id"] not in have], fit, S)
            self.done = have | {h["id"] for h in houses}
        app.job(go, "%d buildings added. %s Undo takes them out." % (len(houses), tally(houses)), lambda ok: self.fresh())

    # -- matching the drawing to the map
    def unplace(self):
        def fn(m):
            for j in m.kind("junc"):
                if j.pop("geo", None):
                    m.touch(j["id"], False)
        self.app.edit(fn, "Match two places on the map")

    def chose(self, g):
        """A place on the map was clicked: ask for the same one in the drawing."""
        if self.fit or self.busy:
            return
        self.half = g
        S = self.app.view.S

        def got(p):
            self.half = None
            self.pairs.append(((p[0][0] / S, p[0][1] / S), g))
            if len(self.pairs) == 2:
                (d1, g1), (d2, g2) = self.pairs
                try:
                    fit = B.match(d1, d2, g1, g2)
                except B.Trouble as x:
                    self.pairs = []
                    self.fresh()
                    return self.app.message(str(x), True)

                def fn(m):
                    for j in m.kind("junc"):
                        j["geo"] = fit.keep()
                        m.touch(j["id"], False)
                self.app.edit(fn, "The drawing is matched to the map. Press Find for the buildings.")
            self.fresh()
        self.app.light(None)
        self.app.ask("one", ["Click the same place in the drawing"], True, got)
        self.fresh()

    def dropped(self):
        """The pick in CADCraft was given up."""
        if self.half:
            self.half = None
            self.fresh()

    # -- the map
    def map(self):
        self.c = c = tk.Canvas(self.app.panel, bg="#15181d", height=60, highlightthickness=1, highlightbackground="#4a515c", cursor="crosshair" if not self.fit else "fleur")
        c.pack(fill="both", expand=True, pady=(4, 2))
        st = {}

        def down(e): st.update(x=e.x, y=e.y, far=False)

        def move(e):
            if st and (st["far"] or abs(e.x - st["x"]) + abs(e.y - st["y"]) > 5):
                x, y, k = self.view
                self.view = x - (e.x - st["x"]) / k, y + (e.y - st["y"]) / k, k
                st.update(x=e.x, y=e.y, far=True)
                self.paint()

        def up(e):
            if st and not st["far"] and not self.fit and not self.half:
                self.chose(self.snap(e.x, e.y))
            st.clear()

        def zoom(e, k):
            x, y, s = self.view
            gx, gy = self.place(e.x, e.y)
            n = min(max(s * k, 0.2), 30)
            self.view = gx - (e.x - c.winfo_width() / 2) / n, gy + (e.y - c.winfo_height() / 2) / n, n
            self.paint()
        c.bind("<Configure>", lambda e: self.paint())
        c.bind("<Button-1>", down)
        c.bind("<B1-Motion>", move)
        c.bind("<ButtonRelease-1>", up)
        c.bind("<Button-4>", lambda e: zoom(e, 1.25))
        c.bind("<Button-5>", lambda e: zoom(e, 0.8))
        c.bind("<MouseWheel>", lambda e: zoom(e, 1.25 if e.delta > 0 else 0.8))

    def spot(self, g):
        x, y, k = self.view
        return self.c.winfo_width() / 2 + (g[0] - x) * k, self.c.winfo_height() / 2 - (g[1] - y) * k

    def place(self, px, py):
        x, y, k = self.view
        return x + (px - self.c.winfo_width() / 2) / k, y - (py - self.c.winfo_height() / 2) / k

    def snap(self, px, py):
        """The corner or road junction nearest to a click, if there is one close by."""
        ps = [p for h in self.houses or () for p in h["ring"]] + [p for _, r in self.roads for p in r]
        near = min(ps, key=lambda p: math.dist(self.spot(p), (px, py)), default=None)
        return near if near and math.dist(self.spot(near), (px, py)) < 12 else self.place(px, py)

    def paint(self):
        c = self.c
        W, H = c.winfo_width(), c.winfo_height()
        if W < 10:
            return
        if self.view is None:
            r = self.reach + 40 if self.fit else 160
            self.view = (*self.at, min(W, H) / 2 / r)
        c.delete("all")
        k = self.view[2]
        for name, pts in self.roads:
            c.create_line(*[v for p in pts for v in self.spot(p)], fill="#59616d", width=max(2, 5 * k if name else 2 * k), capstyle="round", joinstyle="round")
        near = {h["id"] for h in self.near()}
        for h in self.houses or ():
            on = not self.fit or h["id"] in near
            col = "#8a7565" if not self.fit else "#5a5f68" if not on else "#3c8f55" if h["id"] in self.done else {"survey": "#c08a5a", "map": "#b39a4a", "guess": "#8d6f86"}[h["how"]]
            pts = [self.spot(p) for p in h["ring"]]
            c.create_polygon(*[v for p in pts for v in p], fill=col if on else "", outline="#15181d" if on else col)
            if self.fit and on and (max(p[0] for p in pts) - min(p[0] for p in pts)) > 26:
                c.create_text(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), text="%.1f" % h["high"], fill="#ffffff", font=(FONT, 7))
        said = set()
        for name, pts in sorted(self.roads, key=lambda r: -len(r[1])):
            x, y = self.spot(pts[len(pts) // 2])
            if name and name not in said and 0 < x < W and 0 < y < H and len(said) < 14:
                said.add(name)
                t = c.create_text(x, y, text=name, fill=FG, font=(FONT, 8))
                c.tag_lower(c.create_rectangle(*c.bbox(t), fill="#23272e", outline=""), t)
        if self.fit:                                             # the model on top, to see that it lies where it should
            m = self.app.view
            for a in m.kind("arm"):
                c.create_line(*[v for p in a["pts"] for v in self.spot(self.fit.grid((p[0] / m.S, p[1] / m.S)))], fill="#4fd1d9", width=3)
        for i, g in enumerate([g for _, g in self.pairs] + ([self.half] if self.half else [])):
            x, y = self.spot(g)
            c.create_oval(x - 9, y - 9, x + 9, y + 9, fill="#ffd600", outline="#101214")
            c.create_text(x, y, text=str(i + 1), fill="#101214", font=(FONT, 9, "bold"))
        k = self.view[2]                                         # a scale bar
        n = next((n for n in (5, 10, 20, 50, 100, 200) if n * k > 50), 200)
        c.create_line(12, H - 12, 12 + n * k, H - 12, fill=FG, width=3)
        c.create_text(12, H - 22, text="%d m" % n, anchor="w", fill=FG, font=(FONT, 8))


def tally(houses):
    how = [h.get("how") for h in houses]
    out = ["%d measured" % how.count("survey")] * bool(how.count("survey")) + ["%d from the map's own height" % how.count("map")] * bool(how.count("map")) + \
          ["%d taken as %g m" % (how.count("guess"), B.USUAL)] * bool(how.count("guess"))
    return "Heights: " + ", ".join(out) + "." if out else ""
