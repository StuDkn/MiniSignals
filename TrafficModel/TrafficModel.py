#!/usr/bin/env python3
"""Traffic Model: build a traffic signal model graphically, to scale, on a CADCraft drawing.

Start CADCraft with its control port open (cadcraft --control 7979; the Mini Signals
ribbon does this), then run   python3 TrafficModel.py [--connect 127.0.0.1:7979]
"""
import argparse
import copy
import math
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Shared"))
import cad
import filebox
import keys
import model as M
import report
import signals
import steps

HERE = os.path.dirname(os.path.abspath(__file__))
BG, BAR, TILE, HOVER, ON, FG, DIM = "#23272e", "#1b1e24", "#2f353e", "#3c4450", "#1f6f78", "#e8eaee", "#9aa3af"
FONT = "DejaVu Sans" if os.name != "nt" else "Segoe UI"
LETTERS = "ABCDEFGHIJKLMNOP"
PERIODS = dict(signals.PERIODS)


def hexcol(c): return "#%02x%02x%02x" % tuple(c)


class Tip:
    def __init__(self, w, text):
        self.w, self.text, self.top, self.job = w, text, None, None
        w.bind("<Enter>", self.wait, add="+")
        w.bind("<Leave>", self.hide, add="+")
        w.bind("<Button>", self.hide, add="+")
    def wait(self, _): self.job = self.w.after(500, self.show)
    def show(self):
        self.top = t = tk.Toplevel(self.w)
        t.wm_overrideredirect(True)
        t.attributes("-topmost", True)
        tk.Label(t, text=self.text, bg="#fff8dc", fg="#202020", font=(FONT, 9), justify="left", wraplength=300,
                 padx=6, pady=4, bd=1, relief="solid").pack()
        t.update_idletasks()
        x = min(self.w.winfo_rootx(), self.w.winfo_screenwidth() - t.winfo_reqwidth() - 8)
        t.wm_geometry("+%d+%d" % (max(x, 0), self.w.winfo_rooty() + self.w.winfo_height() + 4))
    def hide(self, _=None):
        if self.job:
            self.w.after_cancel(self.job)
        if self.top:
            self.top.destroy()
        self.job = self.top = None


class Tile(tk.Canvas):
    """A picture button: an icon or a painted picture, with a short name under it."""
    icons = {}

    def __init__(self, parent, icon=None, name="", tip="", cmd=None, paint=None, w=62, h=66, on=False):
        super().__init__(parent, width=w, height=h, bg=TILE, highlightthickness=2, highlightbackground=TILE,
                         cursor="hand2", takefocus=1)
        self.icon, self.name, self.cmd, self.paint, self.w_, self.h_, self.on = icon, name, cmd, paint, w, h, on
        self.shown = None
        self.bind("<Button-1>", lambda e: (self.configure(bg=ON), self.save_typed()))
        self.bind("<ButtonRelease-1>", lambda e: self.configure(bg=self.back(True)))
        self.bind("<Enter>", lambda e: self.configure(bg=self.back(True)))
        self.bind("<Leave>", lambda e: self.configure(bg=self.back()))
        self.bind("<ButtonRelease-1>", lambda e: self.cmd and self.cmd(), add="+")
        self.bind("<Return>", lambda e: self.cmd and self.cmd())
        self.bind("<space>", lambda e: self.cmd and self.cmd())
        if tip:
            Tip(self, tip)
        self.show()

    def save_typed(self):
        """What is in a box is saved when a button is pressed, as if Enter had been. Its own - and + add to it instead."""
        e = self.focus_get()
        if getattr(e, "unsaved", None) and e.master is not self.master and e.unsaved():
            e.put()

    def back(self, hover=False): return ON if self.on else HOVER if hover else TILE

    @classmethod
    def picture(cls, name):
        if name not in cls.icons:
            cls.icons[name] = tk.PhotoImage(file=os.path.join(HERE, "Icons", name + ".png"))
        return cls.icons[name]

    def show(self, on=None, icon=None):
        if on is not None:
            self.on = on
        self.icon = icon or self.icon
        if self.shown == (self.on, self.icon):
            return
        self.shown = self.on, self.icon
        self.delete("all")
        self.configure(bg=self.back(), highlightbackground="#4fd1d9" if self.on else TILE)
        text_h = 13 if self.name else 0
        if self.icon:
            self.create_image(self.w_ / 2 + 2, (self.h_ - text_h) / 2 + 2, image=self.picture(self.icon))
        if self.paint:
            self.paint(self, self.w_ + 4, self.h_ + 2 - text_h)
        if self.name:
            t = self.create_text(self.w_ / 2 + 2, self.h_ - 5, text=self.name, fill=FG, font=(FONT, 8))
            x0, _, x1, _ = self.bbox(t)
            if x1 - x0 > self.w_ + 4:                            # Windows' letters are wider
                self.itemconfigure(t, font=(FONT, 7))


def paint_shapes(c, shapes, win, pick=None):
    """Draw the model's shapes on a Tk canvas; win is the part of the drawing to fit."""
    if c.winfo_width() < 2:
        c.update_idletasks()
    W, H = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
    (x0, y0), (x1, y1) = win
    k = min(W / max(x1 - x0, 1e-6), H / max(y1 - y0, 1e-6)) * 0.94
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    def P(p): return (W / 2 + (p[0] - cx) * k, H / 2 - (p[1] - cy) * k)
    for s in shapes:
        col = hexcol(s["rgb"]) if s["rgb"] else FG
        hot = pick and s["tag"] == pick
        if s["t"] == "line":
            pts = [v for p in s["pts"] + (s["pts"][:1] if s["closed"] else []) for v in P(p)]
            c.create_line(*pts, fill="#ffe100" if hot and s["w"] == 0 else col,
                          width=max(s["w"] * k, 2 if hot else 1), capstyle="butt")
        elif s["t"] == "fill":
            c.create_polygon(*[v for p in s["pts"] for v in P(p)], fill="#ffe98a" if hot and s["alpha"] < 1 else col, outline="")
        elif s["t"] == "disc":
            (x, y), r = P(s["c"]), s["r"] * k
            c.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="#28282c")
            if s["rgb2"]:
                c.create_arc(x - r, y - r, x + r, y + r, start=180, extent=180, fill=hexcol(s["rgb2"]), outline="")
        elif s["h"] * k >= 4:
            c.create_text(*P(s["p"]), text=s["s"], fill=col, angle=math.degrees(s["rot"]) % 360,
                          font=(FONT, -max(int(s["h"] * k * 1.25), 6)))
    return lambda x, y: (cx + (x - W / 2) / k, cy - (y - H / 2) / k)


def bare(items):
    """A copy of the model's items without the animation's settings and its place on the map, which change no results."""
    return copy.deepcopy({k: {a: b for a, b in i.items() if a not in ("anim", "geo")} for k, i in items.items()})


def show_file(path):
    """Open a saved file with whatever this computer uses for it."""
    try:
        os.startfile(path) if os.name == "nt" else subprocess.Popen(
            ["open" if sys.platform == "darwin" else "xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass                                      # saved, but there is nothing here to show it with


def replace(old, new, **pack):
    """Put a newly built frame where the old one was, with the keyboard still in the same place
    and anything half typed there kept, if both are about the same thing."""
    way, f = [], old.focus_get() if old else None
    was = f
    while f is not None and f is not old:
        way.append(f.master.winfo_children().index(f) if f.master else 0)
        f = f.master
    if old:
        old.pack_forget()
    new.pack(**pack)
    if old and f is old and way:
        w = new
        for i in reversed(way):
            kids = w.winfo_children()
            w = kids[i] if i < len(kids) else None
            if w is None:
                break
        if w is not None:
            w.focus_set()
            if getattr(old, "about", 0) == getattr(new, "about", 1) and getattr(was, "unsaved", None) and was.unsaved() and getattr(w, "what", None) == was.what:
                at = was.index("insert")
                w.delete(0, "end")
                w.insert(0, was.get())
                w.icursor(at)
    if old:
        old.destroy()


class App:
    TOOLS = [[("trace", "Trace Arm", "Build an arm from your drawing: click each lane edge across the stop line, then back along the kerb. The lane widths are measured from your clicks."),
              ("entry", "Entry Arm", "Lanes leading into the junction. Click the nearside kerb at the stop line, then back along the kerb."),
              ("exit", "Exit Arm", "Lanes leading away from the junction. Click the nearside kerb where the exit starts, then along it."),
              ("both", "Two-Way", "An entry and an exit together. Click the centre line at the junction, then back along it."), None,
              ("lane_left", "Lane Left", "Add a full lane on the driver's left of a lane"),
              ("lane_right", "Lane Right", "Add a full lane on the driver's right of a lane"),
              ("short_left", "Short Left", "Add a short lane (flare) on the driver's left of a lane"),
              ("short_right", "Short Right", "Add a short lane (flare) on the driver's right of a lane"), None,
              ("flows", "Flows", "How much traffic goes from each zone to each other one, and growth for a future year")],
             [("connect", "Connect", "Join lanes: click the lane traffic leaves, then the lane it goes to: an exit, or the lane on to the next stop line. Turn arrows, radius and cruise time follow from the drawing."),
              ("giveway", "Give Way", "Click the movement that gives way, then the one it gives way to. Do it again to remove it."),
              ("weave", "Weaving", "Mark a connector as lane changing between junctions, or clear it"), None,
              ("zone", "Zone", "Where traffic enters and leaves the model. Click beside the outer end of an arm: it joins the nearest entry and exit."),
              ("ped", "Crossing", "A signalled pedestrian crossing: click one kerb, then the other. Its walking time is measured."),
              ("junction", "Junction", "Add a junction label. New arms join the nearest junction."),
              ("split", "Split Arm", "Cut an arm in two to put a junction in the middle of it. Its connectors stay at both ends. Do the other side of the road beside it, and both share the junction."), None,
              ("AM", "AM peak", "Show the morning peak: its own flows, stages and timings"),
              ("PM", "PM peak", "Show the evening peak: its own flows, stages and timings"),
              ("OP", "Off peak", "Show the off peak: its own flows, stages and timings"), None,
              ("only", "Model Only", "Turn off every layer that is not part of the traffic model, such as kerbs, ducting and signals. Press again to turn them back on: layers that were off already stay off.")],
             [("undo", "Undo", "Undo the last change in CADCraft"), ("redo", "Redo", "Put back what was undone"),
              ("delete", "Delete", "Delete the selected item, or click one to delete"),
              ("refresh", "Refresh", "Turns amber when model items were moved, copied or erased with CADCraft's own commands. Press it to redraw what joins on to them."), None,
              ("signals", "Signals", "Stages, intergreens, timings and results of a junction, in their own window"),
              ("results", "Results", "Draw the queues on the lanes at their real length, with each lane's degree of saturation. Press again to clear them."),
              ("animate", "Animate", "Watch traffic drive through the junction, at your flows and timings, and save it as a video"),
              ("control", "Control", "Detectors, and signals that respond to them, compared with fixed times on the same traffic"),
              ("buildings", "Buildings", "Bring in the real buildings round the junction, with their heights, for the 3D drive. Press it again to go back to the checklist."), None,
              ("fit", "Fit View", "Show the whole model in CADCraft"),
              ("check", "Check", "Look for missing connectors, phases, zones and flows. Press it again to go back to the checklist."),
              ("report", "Report", "A PDF to print: the plan to scale, stages, timings and results of every period")]]

    def __init__(self, root, link):
        self.root, self.cad = root, link
        self.model, self.view = M.Model(1.0), M.Model(1.0)
        self.doc, self.rev, self.sel, self.moved = None, None, None, set()
        self.also = ""                            # Lisp to run in the same undo step as an edit
        self.selection = None                     # the item or lane shown in the panel
        self.jobs, self.posts = queue.Queue(), queue.Queue()
        self.pick = None                          # (tool, what to do with the points) while picking
        self.pick_mode, self.prompt = None, ""
        self.tool, self.online, self.signals, self.flows, self.anim, self.control = None, None, None, None, None, None
        self.giving = None                        # the movement being offered to give way to
        self.checking = False                     # the model check is in the panel, in place of the checklist
        self.siting, self.site = False, None      # the Buildings page is there instead
        self.check_at = 0.0                       # how far down it is scrolled
        self.count, self.width, self.way, self.flare, self.route, self.room = 2, 3.25, "in", 30.0, "auto", 20.0
        self.rows, self.reported = [], None                      # the model as it was when its report was last saved
        self.waiting, self.built, self.choices = set(), None, None    # numbers being stepped; what the panel and choices show
        root.title("Traffic Model")
        root.configure(bg=BG)
        root.minsize(694, 640)
        root.geometry("694x%d" % min(970, root.winfo_screenheight() - 90))
        root.attributes("-topmost", True)
        root.iconphoto(True, Tile.picture("app"))
        keys.number_pad(root)
        self.build()
        threading.Thread(target=self.work, daemon=True).start()
        self.pump()

    # -- the window -----------------------------------------------------------
    def build(self):
        self.tiles = {}
        for row in self.TOOLS:
            f = tk.Frame(self.root, bg=BAR)
            f.pack(fill="x", ipady=2)
            for t in row:
                if t is None:
                    tk.Frame(f, bg="#4a515c", width=1).pack(side="left", fill="y", padx=5, pady=6)
                    continue
                k = t[0]
                self.tiles[k] = Tile(f, k, t[1], t[2], lambda k=k: self.press(k), w=50 if k in PERIODS else 62 if row is self.TOOLS[0] else 48 if row is self.TOOLS[2] else 52)
                self.tiles[k].pack(side="left", padx=2, pady=2)
        # set heights, so that no button moves while it is being used
        self.strip = tk.Frame(self.root, bg=BG, height=84)
        self.strip.pack_propagate(False)
        self.strip.pack(fill="x", padx=8, pady=(6, 0))
        self.say = tk.Label(self.root, bg=BG, fg="#ffe98a", font=(FONT, 10), anchor="w", justify="left", wraplength=600)
        self.say.pack(fill="x", padx=10, pady=4)
        self.canvas = tk.Canvas(self.root, bg="#15181d", height=240, highlightthickness=1, highlightbackground="#4a515c")
        self.canvas.pack(fill="x", padx=8)
        self.canvas.bind("<Configure>", lambda e: self.picture())
        self.canvas.bind("<Button-1>", self.canvas_click)
        self.unproject = None
        self.root.bind("<Left>", lambda e: self.step_key(e, -1))
        self.root.bind("<Right>", lambda e: self.step_key(e, 1))
        self.panel = tk.Frame(self.root, bg=BG)
        self.status = tk.Label(self.root, bg=BAR, fg=DIM, font=(FONT, 9), anchor="w", padx=8, pady=3)
        self.status.pack(fill="x", side="bottom")
        self.nextbar = tk.Canvas(self.root, bg=BAR, height=30, highlightthickness=0, cursor="hand2")
        self.nextbar.bind("<Button-1>", lambda e: self.choose(None))
        self.nextbar.bind("<Configure>", lambda e: self.next_picture())
        Tip(self.nextbar, "Go back to the list")
        self.panel.pack(fill="both", expand=True, padx=8, pady=6)
        self.options()
        self.show()

    def message(self, s, bad=False):
        self.say.configure(text=s, fg="#ff9a8a" if bad else "#ffe98a")
        if bad and s and self.signals and self.signals.alive():     # where the work is being done, too
            self.signals.tell(s)

    def options(self):
        """The choices for the tool in use, as pictures."""
        now = (self.tool, self.pick_mode, self.way, self.count, self.flare, self.route, self.room)
        if now == self.choices:
            return
        self.choices = now
        self.place_next()
        for w in self.strip.winfo_children():
            w.destroy()
        t = self.tool
        def cell(title):
            f = tk.Frame(self.strip, bg=BG)
            f.pack(side="left", padx=(0, 14))
            tk.Label(f, text=title, bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w")
            g = tk.Frame(f, bg=BG)
            g.pack()
            return g
        if t in ("trace",):
            g = cell("Which way traffic goes")
            for v, i, n, tip in (("in", "entry", "Into it", "Lanes with a stop line"), ("out", "exit", "Out of it", "Lanes leading away"),
                                 ("join", "join", "Only joins", "Lanes that lead on to others with no signal or stop line. Click across where they end.")):
                Tile(g, i, n, tip, lambda v=v: self.option("way", v), on=self.way == v).pack(side="left", padx=1)
        if t == "connect":
            g = cell("Path across the junction")
            for v, i, n, tip in (("auto", "path_auto", "Automatic", "The smoothest way from one lane to the other"),
                                 ("draw", "path_draw", "Draw it", "After the two lanes, click the points it goes through, then press Enter")):
                Tile(g, i, n, tip, lambda v=v: self.option("route", v), on=self.route == v).pack(side="left", padx=1)
        if t in ("entry", "exit", "both"):
            g = cell("Lanes" + (" on the entry (the exit has one)" if t == "both" else ""))
            for n in (1, 2, 3, 4):
                def paint(c, w, h, n=n):
                    for i in range(n):
                        c.create_rectangle(w / 2 + (i - n / 2) * 11, 6, w / 2 + (i + 1 - n / 2) * 11, h - 3, fill="#8b929c", outline="#ffffff")
                Tile(g, None, str(n), "", lambda n=n: self.option("count", n), paint, 50, 60, self.count == n).pack(side="left", padx=1)
        if t in ("entry", "exit", "both"):
            g = cell("Lane width: drag the edge")
            self.width_picture(g, self.width, lambda v: setattr(self, "width", v)).pack()
        if t in ("short_left", "short_right"):
            g = cell("Length of the short lane")
            for n in (10, 20, 30, 50, 80):
                def paint(c, w, h, n=n):
                    b = 8 + n * 0.45
                    c.create_rectangle(w / 2 - 12, 4, w / 2, h - 2, fill="#8b929c", outline="")
                    c.create_polygon(w / 2 + 1, 4, w / 2 + 13, 4, w / 2 + 13, b - 5, w / 2 + 1, b + 3, fill="#ffe98a")
                Tile(g, None, "%d m" % n, "", lambda n=n: self.option("flare", float(n)), paint, 50, 60, self.flare == n).pack(side="left", padx=1)
        if t == "split":
            g = cell("Gap left for the junction")
            for n in (10, 15, 20, 30, 40):
                def paint(c, w, h, n=n):
                    b = 2 + n * 0.3
                    for y in ((2, h / 2 - b), (h / 2 + b, h - 2)):
                        c.create_rectangle(w / 2 - 8, y[0], w / 2 + 8, y[1], fill="#8b929c", outline="")
                    c.create_line(w / 2, h / 2 + b, w / 2, h / 2 - b, fill="#4fd1d9", width=2)
                Tile(g, None, "%d m" % n, "", lambda n=n: self.option("room", float(n)), paint, 50, 60, self.room == n).pack(side="left", padx=1)
        if self.pick_mode:
            g = cell("In CADCraft")
            if self.pick_mode == "points":
                Tile(g, "finish", "Finish", "No more points (the same as Enter in CADCraft)",
                     lambda: self.job(lambda: self.cad.tool("command_line", text=""), ""), w=56, h=60).pack(side="left", padx=1)
            Tile(g, "stop", "Stop", "Stop this tool (the same as Esc in CADCraft)", self.stop, w=56, h=60).pack(side="left", padx=1)
        if not self.strip.winfo_children():
            tk.Frame(self.strip, bg=BG, height=1).pack()

    def option(self, key, v):
        setattr(self, key, v)
        self.options()

    def width_picture(self, parent, value, done, w=230):
        """A lane drawn to scale whose edge can be dragged; the arrow keys and wheel work too."""
        c = tk.Canvas(parent, width=w, height=60, bg=TILE, highlightthickness=0, cursor="sb_h_double_arrow")
        st = {"v": value}
        def draw():
            c.delete("all")
            k = 36
            x = 8 + st["v"] * k
            c.create_rectangle(8, 4, x, 40, fill="#8b929c", outline="")
            c.create_line(8, 4, 8, 40, fill="#ffffff", width=3)
            c.create_line(x, 4, x, 40, fill="#ffe100", width=4)
            cx = 8 + st["v"] * k / 2                      # a 1.8 m car, for size
            c.create_rectangle(cx - 0.9 * k, 14, cx + 0.9 * k, 40, fill="#4696f0", outline="#15181c")
            c.create_rectangle(cx - 0.7 * k, 19, cx + 0.7 * k, 28, fill="#bfe0ff", outline="")
            c.create_text(8 + st["v"] * k / 2, 51, text="%.2f m" % st["v"], fill=FG, font=(FONT, 9, "bold"))
        def move(e):
            st["v"] = round(min(max((e.x - 8) / 36, 2.0), 6.0) * 20) / 20
            draw()
        def step(d):
            st["v"] = round(min(max(st["v"] + d, 2.0), 6.0), 2)
            draw()
            done(st["v"])
        c.bind("<Button-1>", move)
        c.bind("<B1-Motion>", move)
        c.bind("<ButtonRelease-1>", lambda e: done(st["v"]))
        c.bind("<Button-4>", lambda e: step(0.05))
        c.bind("<Button-5>", lambda e: step(-0.05))
        c.bind("<MouseWheel>", lambda e: step(0.05 if e.delta > 0 else -0.05))
        draw()
        return c

    def stepper(self, parent, title, value, unit, step, done, lo=0.0, hi=1e5, fmt="%g", measure=None):
        """A number with - and + tiles, typed over if wanted, and a ruler to measure it on the drawing."""
        f = tk.Frame(parent, bg=BG)
        tk.Label(f, text=title, bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w")
        g = tk.Frame(f, bg=BG)
        g.pack()
        var, st = tk.StringVar(value=fmt % value), {"v": value, "to": None, "job": None}
        def send():
            v, st["to"], st["job"] = st["to"], None, None
            self.waiting.discard(f)
            if v is not None and fmt % v != fmt % st["v"]:
                st["v"] = v
                done(v)
        def put(d=0.0):
            """Clicks close together add up and are sent as one change."""
            try:
                v = float(var.get().replace(",", "").replace(" ", "")) + d
                if v != v:
                    raise ValueError
            except ValueError:
                self.message("%s: \"%s\" is not a number, so it stays at %s." % (title.split(",")[0], var.get(), fmt % st["v"]), True)
                return var.set(fmt % st["v"])
            v = min(max(v, lo), hi)
            var.set(fmt % v)
            st["to"] = v
            if st["job"]:
                f.after_cancel(st["job"])
                st["job"] = None
            if not d:
                return send()
            self.waiting.add(f)
            st["job"] = f.after(250, send)
        def show(v):
            """The value in the drawing, unless this one is being changed."""
            typing = f.focus_get() is e and var.get() != fmt % st["v"]
            if st["to"] is None and not typing:
                st["v"] = v
                var.set(fmt % v)
        f.show = show
        f.bind("<Destroy>", lambda ev: ev.widget is f and st["to"] is not None and send())
        def sign(s):
            return lambda c, w, h: (c.create_line(8, h / 2, w - 8, h / 2, fill=FG, width=3),
                                    s > 0 and c.create_line(w / 2, h / 2 - 7, w / 2, h / 2 + 7, fill=FG, width=3))
        Tile(g, None, "", "", lambda: put(-step), sign(-1), 22, 26).pack(side="left")
        e = tk.Entry(g, textvariable=var, width=6, bg="#15181d", fg=FG, insertbackground=FG, relief="flat",
                     justify="center", font=(FONT, 11))
        e.pack(side="left", ipady=4)
        e.unsaved, e.put, e.what = lambda: st["to"] is None and var.get() != fmt % st["v"], put, title.split(",")[0]
        e.bind("<Return>", lambda _: put())
        e.bind("<FocusOut>", lambda _: put())
        Tile(g, None, "", "", lambda: put(step), sign(1), 22, 26).pack(side="left")
        tk.Label(g, text=unit, bg=BG, fg=DIM, font=(FONT, 9)).pack(side="left", padx=(3, 0))
        if measure:
            Tile(g, None, "", "Measure it: click two points on the drawing", lambda: self.measure(done if measure is True else measure),
                 lambda c, w, h: c.create_image(w / 2, h / 2, image=self.small("measure")), 28, 26).pack(side="left", padx=2)
        return f

    def small(self, name):
        k = name + "/2"
        if k not in Tile.icons:
            Tile.icons[k] = Tile.picture(name).subsample(2)
        return Tile.icons[k]

    def entry(self, parent, title, value, done, width=26):
        f = tk.Frame(parent, bg=BG)
        tk.Label(f, text=title, bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w")
        e = tk.Entry(f, width=width, bg="#15181d", fg=FG, insertbackground=FG, relief="flat", font=(FONT, 10))
        e.insert(0, value)
        e.pack(ipady=4)
        sent = [value]
        def put(_=None):
            if e.get() != sent[0]:
                sent[0] = e.get()
                done(e.get())
        e.unsaved, e.put, e.what = lambda: e.get() != sent[0], put, title
        e.bind("<Return>", put)
        e.bind("<FocusOut>", put)
        return f

    # -- the panel for the selected item ---------------------------------------
    def show(self):
        v, s = self.view, self.selection
        if self.built == (s, self.checking, self.siting, v.items):
            return
        self.rows = steps.steps(v, self.reported == bare(v.items) and bool(v.items))
        old, self.panel = self.panel, tk.Frame(self.root, bg=BG)
        r = v.lane(s) if s else None
        i = v.get(s) if s and not r else None
        if s and not r and not i:
            self.selection = s = None
        if r:
            self.lane_panel(s, *r)
        elif i:
            getattr(self, i["k"] + "_panel")(i)
        elif self.checking:
            self.check_list()
        elif self.siting:
            self.site.build()
        else:
            self.checklist()
        self.panel.about = s
        listing = (self.checking or self.siting) and not self.selection
        high = 110 if listing and (self.siting or self.root.winfo_height() < 800) else 240      # room for the list in a short window
        if self.selection and old.winfo_ismapped():              # and for every button of the item shown
            self.panel.update_idletasks()
            high = max(110, min(high, self.canvas.winfo_height() + old.winfo_height() - self.panel.winfo_reqheight()))
        self.canvas.configure(height=high)
        replace(old, self.panel, fill="both", expand=True, padx=8, pady=6)
        self.built = s, self.checking, self.siting, v.items
        for n in ("check", "buildings"):
            self.tiles[n].show(on=self.lit(n))
        self.place_next()
        self.picture()

    # -- the checklist: what to do, in order, shown while nothing is selected
    ICONS = {"arms": "both", "phases": "sig"}

    @staticmethod
    def mark(c, x, y, state, n, now=False):
        """A tick, a number to do, or a dash for what a site may not need."""
        if state == steps.DONE:
            c.create_oval(x - 9, y - 9, x + 9, y + 9, fill="#3cbe5a", outline="")
            c.create_line(x - 4, y, x - 1, y + 4, x + 5, y - 4, fill="#ffffff", width=2)
        elif state == steps.EXTRA:
            c.create_oval(x - 9, y - 9, x + 9, y + 9, outline="#5b6470", dash=(2, 2))
            c.create_line(x - 3, y, x + 4, y, fill=DIM, width=2)
        else:
            c.create_oval(x - 9, y - 9, x + 9, y + 9, fill="#ffd600" if now else "", outline="#ffd600" if now else DIM)
            c.create_text(x, y, text=str(n), fill="#101214" if now else FG, font=(FONT, 8, "bold"))

    def checklist(self):
        need = [r for r in self.rows if r[2] != steps.EXTRA]
        now = steps.following(self.rows)
        self.title("%d of %d done. Next: %s" % (sum(r[2] == steps.DONE for r in need), len(need), now[1]) if now else "All done. Click any item to change it.")
        c = tk.Canvas(self.panel, bg=BG, highlightthickness=0, height=60)
        c.pack(fill="both", expand=True)
        c.bind("<Configure>", lambda e, rows=self.rows: self.list_picture(c, rows))

    def list_picture(self, c, rows):
        c.delete("all")
        W, H, now = c.winfo_width(), c.winfo_height(), steps.following(rows)
        cols = 1 if H >= 22 * len(rows) else 2                 # two columns, without the words, in a short window
        n = -(-len(rows) // cols)
        h, w = max(min(H / n, 29), 20), W / cols
        for i, (key, name, state, words, item) in enumerate(rows):
            x, y, tag = i // n * w, i % n * h, "step:" + key
            hot = now and key == now[0]
            back = ON if hot else TILE
            c.create_rectangle(x, y, x + w - 3, y + h - 2, fill=back, outline="#4fd1d9" if hot else back, tags=(tag, "back:" + key))
            m = y + h / 2 - 1
            self.mark(c, x + 15, m, state, i + 1, hot)
            c.create_image(x + 44, m, image=self.small(self.ICONS.get(key, key)))
            c.create_text(x + 64, m, text=name, anchor="w", fill=DIM if state == steps.EXTRA else FG, font=(FONT, 9, "bold"))
            if cols == 1:
                room = W - 236 - (64 if key == "arms" else 8)
                c.create_text(x + 236, m, text=self.cut(words, room), anchor="w", fill=FG if hot else DIM, font=(FONT, 9))
            tools = ()
            if key == "arms":
                tools = ("trace", "both")
                for j, k in enumerate(tools):
                    X = x + w - 58 + j * 28
                    c.create_rectangle(X, y + 1, X + 26, y + h - 4, fill=HOVER, outline="", tags="tool:" + k)
                    c.create_image(X + 13, m, image=self.small(k), tags="tool:" + k)
            c.create_rectangle(x, y, x + w - (62 if tools else 3), y + h - 2, fill="", outline="", tags="hit:" + key)
            for k in tools:
                c.tag_bind("tool:" + k, "<ButtonRelease-1>", lambda e, k=k: self.press(k))
        def find(e):
            for t in (t for o in reversed(c.find_overlapping(e.x, e.y, e.x, e.y)) for t in c.gettags(o)):
                if t.startswith("tool:"):
                    return None
                if t.startswith(("hit:", "step:")):
                    return t.split(":")[1]
        def over(e):
            k = find(e)
            for r in rows:
                c.itemconfigure("back:" + r[0], fill=ON if now and r[0] == now[0] else HOVER if r[0] == k else TILE)
            c.configure(cursor="hand2" if k or c.find_withtag("current") else "")
        c.bind("<Motion>", over)
        c.bind("<Leave>", lambda e: over(e))
        c.bind("<ButtonRelease-1>", lambda e: (lambda k: k and self.do_step(next(r for r in rows if r[0] == k)))(find(e)))

    def cut(self, s, room):
        import tkinter.font as F
        if not hasattr(self, "small_font"):
            self.small_font = F.Font(font=(FONT, 9))
        if self.small_font.measure(s) <= room:
            return s
        while s and self.small_font.measure(s + "...") > room:
            s = s[:-1]
        return s.rstrip(" ,.") + "..."

    def do_step(self, row):
        """Open what does this step, or go to the item that still needs it."""
        key, _, state, _, item = row
        if key == "arms":
            return self.press("both")
        if key == "zone" and state != steps.DONE and self.view.kind("arm"):
            import flows
            return self.edit(flows.add_zones, "Zones added")
        if key in ("phases", "giveway") and item:
            return self.goto(item)
        if key == "phases":
            return self.message("Click a lane or crossing, then its letter." if self.view.kind("arm") else "Draw some arms first.", not self.view.kind("arm"))
        if key == "results" and state == steps.DONE:
            return self.message("The results are on the drawing. The Results button clears them.")
        if key == "signals" and item:
            return self.open_signals(item)
        self.press(key)

    def place_next(self):
        """The one line version goes where a tool's choices would, so it takes no room from the panel."""
        if self.selection and not self.tool and not self.pick_mode:
            self.nextbar.place(in_=self.strip, x=0, rely=0.5, anchor="w", relwidth=1)
            self.next_picture()
        else:
            self.nextbar.place_forget()

    def next_picture(self):
        """The checklist in one line, while the panel is about one item."""
        c = self.nextbar
        c.delete("all")
        if self.checking or self.siting:
            n = len(self.view.check())
            c.create_line(22, 9, 15, 15, 22, 21, fill=FG, width=2)
            c.create_text(34, 15, anchor="w", fill=FG, font=(FONT, 9), text="Back to the buildings" if self.siting else
                          "Back to the model check: %s" % ("%d to look at" % n if n else "nothing to put right"))
            return
        now = steps.following(self.rows)
        for i, r in enumerate(self.rows):
            self.mark(c, 18 + i * 23, 15, r[2], i + 1, now and r[0] == now[0])
        x = 18 + len(self.rows) * 23
        c.create_text(x, 15, anchor="w", fill=FG, font=(FONT, 9), text=self.cut("Next: %s. %s" % (now[1], now[3]) if now else "All done", max(c.winfo_width() - x - 8, 60)))

    def title(self, s, close=False, wrap=560):
        f = tk.Frame(self.panel, bg=BG)
        f.pack(fill="x", pady=(0, 4))
        tk.Label(f, text=s, bg=BG, fg=FG, font=(FONT, 10, "bold" if close else "normal"), wraplength=wrap, justify="left").pack(side="left")
        if close:
            Tile(f, None, "", "Back to the model check" if self.checking else "Back to the buildings" if self.siting else "Show the whole model", lambda: self.choose(None),
                 lambda c, w, h: (c.create_line(7, 7, w - 7, h - 7, fill=FG, width=2), c.create_line(7, h - 7, w - 7, 7, fill=FG, width=2)),
                 20, 20).pack(side="right")
        return f

    def row(self):
        f = tk.Frame(self.panel, bg=BG)
        f.pack(fill="x", pady=2)
        return f

    def arrows(self, parent, words, step, tips, side="left"):
        """Back and forward buttons with where they are now between them."""
        f = tk.Frame(parent, bg=BG)
        f.pack(side=side, padx=4)
        def arrow(d):
            return lambda c, w, h: c.create_polygon(w / 2 + 6 * d, h / 2, w / 2 - 5 * d, h / 2 - 8, w / 2 - 5 * d, h / 2 + 8, fill="#4fd1d9")
        Tile(f, None, "", tips[0], lambda: step(-1), arrow(-1), 28, 24).pack(side="left")
        tk.Label(f, text=words, bg=BG, fg=FG, font=(FONT, 9), padx=6).pack(side="left")
        Tile(f, None, "", tips[1], lambda: step(1), arrow(1), 28, 24).pack(side="left")
        return f

    def step_conn(self, d):
        """To the connector before or after the selected one, round to the other end from the last."""
        ids = [c["id"] for c in self.view.order()]
        if ids:
            self.choose(ids[(ids.index(self.selection) + d) % len(ids)] if self.selection in ids else ids[0 if d > 0 else -1])

    def step_key(self, e, d):
        """The arrow keys do the same, unless something is being typed."""
        i = self.view.get(self.selection or "")
        if i and i["k"] == "conn" and not isinstance(self.root.focus_get(), tk.Entry):
            self.step_give(d) if self.giving else self.step_conn(d)

    def step_give(self, d):
        ids = [o["id"] for o in self.view.meets(self.view.get(self.selection))]
        self.giving = ids[(ids.index(self.giving) + d) % len(ids)] if self.giving in ids else ids[0] if ids else None
        self.built = None
        self.show()

    def give_row(self, c):
        """Choosing what a movement gives way to, one after another, without a click on the drawing."""
        v = self.view
        ids = [o["id"] for o in v.meets(c)]
        if self.giving not in ids:
            self.giving = None
            return
        r, on = self.row(), self.giving in c["gw"]
        self.arrows(r, "%s  (%d of %d)" % (v.label(self.giving), ids.index(self.giving) + 1, len(ids)), self.step_give,
                    ("The movement before, of those that meet this one", "The next movement that meets this one"))
        def put():
            self.stop()
            self.set_giveway(c["id"], self.giving, None)
        Tile(r, "giveway", "Gives way" if on else "Give way", "Stop giving way to it" if on else "Give way to the movement shown in red", put, on=on, w=62).pack(side="left", padx=4)
        def done():
            self.giving = self.built = None
            self.stop()
            self.show()
        Tile(r, "finish", "Done", "Close this", done, w=50).pack(side="left")

    def group(self, parent, title):
        f = tk.Frame(parent, bg=BG)
        f.pack(side="left", padx=(0, 12), anchor="n")
        tk.Label(f, text=title, bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w")
        g = tk.Frame(f, bg=BG)
        g.pack(anchor="w")
        return g

    def letters(self, parent, title, value, done):
        g = self.group(parent, title)
        used = {l["ph"] for a in self.view.kind("arm") for l in a["lanes"]} | {p["ph"] for p in self.view.kind("ped")}
        for n, ch in enumerate(LETTERS):
            def paint(c, w, h, ch=ch):
                if ch in used:
                    c.create_oval(3, 3, w - 3, h - 3, outline="#ffd600", width=1)
                c.create_text(w / 2, h / 2, text=ch, fill=FG, font=(FONT, 9, "bold"))
            Tile(g, None, "", "", lambda ch=ch: done("" if ch == value else ch), paint, 21, 21, on=ch == value).grid(row=n // 8, column=n % 8)

    def set_lane(self, ref, key, v, say):
        def fn(m):
            m.lane(ref)[1][key] = v
            m.touch(ref.split(".")[0])
        self.edit(fn, say)

    def lane_panel(self, ref, arm, l, i):
        v = self.view
        n = v.label(ref)
        sf, how = v.satflow(ref)
        self.title("Lane %s   %.1f m long (%.1f PCU)   flow %g PCU/hr   saturation flow %s" %
                   (n, v.lane_len(ref), v.lane_len(ref) / M.PCU, v.flow(ref), "no limit" if sf is None else "%.0f PCU/hr" % sf), True)
        r = self.row()
        g = self.group(r, "Lane width: drag the edge")
        self.width_picture(g, l["w"], lambda w: self.set_lane(ref, "w", w, "Width of lane " + n)).pack(side="left")
        Tile(g, "measure", "", "Measure the lane width: click its two edges on the drawing",
             lambda: self.measure(lambda w: self.set_lane(ref, "w", round(w, 2), "Width of lane " + n)), h=56, w=52).pack(side="left", padx=2)
        join = arm.get("join")
        g = self.group(r, "Control") if not join else None
        for k, ic, nm in ((True, "sig", "Signals"), (False, "nosig", "None")) if not join else ():
            def fn(k=k):
                def f(m):
                    x = m.lane(ref)[1]
                    x["sig"], x["sat"] = k, "calc" if k else "inf"
                    if not k:
                        x["ph"] = x["ar"] = ""
                    m.touch(arm["id"])
                self.edit(f, "Control of lane " + n)
            Tile(g, ic, nm, "", fn, on=l["sig"] == k, w=52).pack(side="left", padx=1)
        if arm["dir"] == "in" and len(arm["lanes"]) > 1 and not join:
            g = self.group(r, "Length")
            Tile(g, "long", "Long", "Runs back to the last junction", lambda: self.edit(lambda m: m.set_short(ref, 0), "Lane %s is long" % n),
                 on=not l["short"], w=52).pack(side="left", padx=1)
            Tile(g, "short", "Short", "A flare fed by the lane beside it", lambda: self.edit(lambda m: m.set_short(ref, self.flare), "Lane %s is short" % n),
                 on=bool(l["short"]), w=52).pack(side="left", padx=1)
        if arm["dir"] == "in" and not join and not l["sig"] and v.priority(arm["id"]):
            sides = v.side_roads(arm["id"])
            side = arm["id"] in sides
            g = self.group(r, "Arm %d here is the" % arm["no"])
            Tile(g, "main_road", "Main road", "The other roads give way to it", lambda: self.priority(arm["id"], "main"), on=bool(sides) and not side, w=62).pack(side="left", padx=1)
            Tile(g, "priority", "Side road", "It gives way to the main road. The road opposite does too", lambda: self.priority(arm["id"], "side"), on=side, w=62).pack(side="left", padx=1)
        r = self.row()
        if l["sig"]:
            self.letters(r, "Phase", l["ph"], lambda p: self.set_lane(ref, "ph", p, "Phase of lane " + n))
            if l["ph"]:
                self.letters(r, "Arrow phase, if it has one", l["ar"], lambda p: self.set_lane(ref, "ar", p, "Arrow phase of lane " + n))
        if l["short"]:
            self.stepper(r, "Short lane length", l["short"], "m", 1, lambda x: self.edit(lambda m: m.set_short(ref, round(x, 1)), "Length of lane " + n),
                         1, 500, "%.1f", True).pack(side="left", anchor="n")
        if v.control(ref) == "siggw":
            self.stepper(r, "Can wait past the stop line", l.get("store", signals.STORE), "PCU", 1,
                         lambda x: self.set_lane(ref, "store", x, "Waiting room of lane " + n), 0, 20).pack(side="left", anchor="n")
        r = self.row()
        if join:
            tk.Label(r, text="Arm %d only joins lanes: it has no signal, stop line or limit." % arm["no"], bg=BG, fg=FG, font=(FONT, 9)).pack(side="left", pady=(0, 4))
            r = self.row()
            return self.arm_fields(r, arm)
        g = self.group(r, "Saturation flow: " + how)
        for k, ic, nm, tip in (("calc", "sat_calc", "Measured", "RR67, from this lane's width and the turning radii on the drawing"),
                               ("typed", "sat_typed", "Typed", "Your own figure, such as a site survey"),
                               ("inf", "sat_inf", "No limit", "For exits and lanes that never hold traffic back")):
            Tile(g, ic, nm, tip, lambda k=k: self.set_lane(ref, "sat", k, "Saturation flow of lane " + n), on=l["sat"] == k, w=56).pack(side="left", padx=1)
        if l["sat"] == "typed":
            self.stepper(r, "Saturation flow", l["s"], "PCU/hr", 10, lambda x: self.set_lane(ref, "s", x, "Saturation flow of lane " + n), 100, 5000).pack(side="left", anchor="n")
        if l["sat"] == "calc":
            g = self.group(r, "Beside the kerb")
            Tile(g, "nearside", "Nearside", "Takes 140 PCU/hr off for a lane beside the kerb",
                 lambda: self.set_lane(ref, "near", not l["near"], "Nearside lane"), on=l["near"], w=56).pack()
            self.stepper(r, "Uphill gradient", l["gr"], "%", 0.5, lambda x: self.set_lane(ref, "gr", x, "Gradient of lane " + n), 0, 20, "%.1f").pack(side="left", anchor="n")
        gw = [c["gw"] for c in v.conns(frm=ref)]
        store = l.get("store", signals.STORE)
        if v.control(ref) == "siggw" and store and any(gw) and not all(gw):         # ahead or left traffic shares the lane
            self.stepper(r, "Others held up behind", min(l.get("free", store), store), "PCU", 1,
                         lambda x: self.set_lane(ref, "free", x, "Turners that can wait before lane " + n + " is held up"), 0, store).pack(side="left", anchor="n")
        r = self.row()
        self.arm_fields(r, arm)

    def arm_fields(self, r, arm):
        def name(s):
            def fn(m):
                m.get(arm["id"])["name"] = s
                m.touch(arm["id"])
            self.edit(fn, "Name of arm %d" % arm["no"])
        self.entry(r, "Name of arm %d" % arm["no"], arm["name"], name, 15).pack(side="left", anchor="n", padx=(0, 10))
        def drop():
            self.edit(lambda m: m.remove(arm["id"]), "Deleted arm %d" % arm["no"])
        Tile(r, "delete", "Whole arm", "Delete arm %d with its lanes and connectors" % arm["no"], drop, w=58).pack(side="right")
        on = bool(arm.get("join"))
        Tile(r, "join", "Only joins", "Arm %d has no signal or stop line: its lanes only lead on to others, such as between two links. Press again to make it %s." % (
             arm["no"], "an exit" if arm["dir"] == "out" or arm.get("exit") else "one with signals"),
             lambda: self.edit(lambda m: m.set_join(arm["id"], not on), "Arm %d %s" % (arm["no"], "only joins lanes. Connect it to the next link" if not on else
                               "is an exit again" if arm.get("exit") else "has signals again: give its lanes their phase letters")),
             on=on, w=58).pack(side="right", padx=(0, 4))
        g = self.group(r, "Move")
        end = "its end" if on else "its stop line" if arm["dir"] == "in" else "where it starts"
        Tile(g, "stop_line", "End" if on else "Stop line" if arm["dir"] == "in" else "Start", "Move %s forwards or back: click the new place on the drawing. Settings and connectors stay." % end,
             lambda: self.move_end(self.selection, end), w=58, h=54).pack(side="left", padx=1)
        Tile(g, "redraw", "Redraw", "Draw arm %d again along a new line. Its lanes, settings and connectors stay." % arm["no"], lambda: self.redraw_arm(arm["id"], end), w=58, h=54).pack(side="left", padx=1)
        if not on:
            to = "an entry" if arm["dir"] == "out" else "an exit"
            g = self.group(r, "Swap to " + to)
            Tile(g, "swap_turn", "Turn round", "Arm %d becomes %s on the same piece of road, with its traffic running the other way. Its connectors are deleted, as they no longer fit." % (
                 arm["no"], to), lambda: self.swap(arm["id"]), w=62, h=54).pack(side="left", padx=1)
            Tile(g, "swap_far", "Other end", "Arm %d becomes %s the junction at its other end. Its traffic runs the same way, and the connectors that lead on to it stay." % (
                 arm["no"], "an entry to" if arm["dir"] == "out" else "an exit from"), lambda: self.swap(arm["id"], True), w=62, h=54).pack(side="left", padx=1)
        js = self.view.kind("junc")
        if len(js) > 1:
            g = self.group(r, "Junction")
            wide = 4 if len(js) > 4 else 2                        # in rows, so that any number fits
            high = max(50 // -(-len(js) // wide), 14)
            box = tk.Frame(g, bg=BG)
            box.pack()
            for n, j in enumerate(js):
                def put(j=j):
                    def fn(m):
                        m.get(arm["id"])["j"] = j["id"]
                        m.touch(arm["id"])
                    self.edit(fn, "Arm %d is at junction %d" % (arm["no"], j["no"]))
                Tile(box, None, "", "%s: J%d" % (j["name"], j["no"]), put, lambda c, w, h, j=j: c.create_text(w / 2, h / 2, text="J%d" % j["no"], fill=FG, font=(FONT, 9)),
                     25, min(high, 25) - 2, on=arm["j"] == j["id"]).grid(row=n // wide, column=n % wide, padx=1, pady=1)

    def swap(self, aid, far=False):
        test = copy.deepcopy(self.view)
        try:
            n = test.swap(aid, far)
        except ValueError as e:
            return self.message(str(e), True)
        a = test.get(aid)
        self.edit(lambda m: m.swap(aid, far), "Arm %d is now an %s %s %s%s%s" % (
            a["no"], *(("entry", "to") if a["dir"] == "in" else ("exit", "from")), test.get(a["j"])["name"],
            ". %d connector%s deleted" % (n, "s" * (n > 1)) if n else "", ". Give its lanes their phase letters" if a["lanes"][0]["sig"] else ""))

    def arm_panel(self, a):
        self.title("Arm %d %s: %d lane%s %s the junction. Click a lane in the picture for its settings." %
                   (a["no"], a["name"], len(a["lanes"]), "s" * (len(a["lanes"]) > 1), "into" if a["dir"] == "in" else "out of"), True)
        self.arm_fields(self.row(), a)

    def conn_panel(self, c):
        v = self.view
        path, r = v.path(c)
        m_, sec = v.cruise(c)
        turn = {"L": "left turn", "R": "right turn", "A": "ahead", "U": "U-turn"}[v.turn(c)]
        on = ", %.1f s with its lanes" % v.drive(c)[1] if v.lane(c["b"])[0]["dir"] == "in" else ""
        f = self.title("%s: %s, %.1f m%s, %.1f s to drive%s" % (v.label(c["id"]), turn, m_, ", radius %.1f m" % r if r else "", sec, on), True, 450)
        ids = [o["id"] for o in v.order()]
        self.arrows(f, "%d of %d" % (ids.index(c["id"]) + 1, len(ids)), self.step_conn, ("The connector before this one. The left arrow key does the same.",
                    "The next connector: each lane's from left to right, then the next lane. The right arrow key does the same."), "right")
        def put(key, x, say):
            def fn(m):
                m.get(c["id"])[key] = x
                m.touch(c["id"])
            self.edit(fn, say)
        r = self.row()
        tk.Label(r, image=Tile.picture("flow"), bg=BG).pack(side="left", padx=(0, 6))
        for k, n in signals.PERIODS:
            on = k == signals.period(v)
            tk.Label(r, image=self.small(k), bg=ON if on else BG, padx=2).pack(side="left", padx=(0, 3))
            self.stepper(r, n + (", PCU/hr" if on else ""), signals.flow_in(v, c, k), "", 10, lambda x, k=k, n=n: self.edit(
                lambda m: signals.set_flow(m, m.get(c["id"]), k, x), n + " flow set"), 0, 9999).pack(side="left", padx=(0, 10))
        if v.grow() != 1:
            tk.Label(r, text="x %g growth\n= %d now" % (round(v.grow(), 3), round(c["flow"] * v.grow())), bg=BG, fg="#ffe98a", font=(FONT, 8), justify="left").pack(side="left")
        r = self.row()
        self.stepper(r, "Cruise speed", c["mph"], "mph", 1, lambda x: put("mph", x, "Speed set"), 3, 70).pack(side="left", padx=(0, 14))
        Tile(r, "weave", "Weaving", "Lane changing between junctions", lambda: put("weave", not c["weave"], "Weaving"), on=c["weave"]).pack(side="left", padx=1)
        g = self.group(r, "Path across the junction")
        Tile(g, "path_auto", "Automatic", "The smoothest way from one lane to the other", lambda: c.get("via") and self.edit(
            lambda m: m.set_via(c["id"]), "Automatic path"), on=not c.get("via"), w=62).pack(side="left", padx=1)
        Tile(g, "path_draw", "Draw it", "Click the points it goes through in CADCraft, then press Enter", lambda: self.draw_path(c["id"]),
             on=bool(c.get("via")), w=62).pack(side="left", padx=1)
        r = self.row()
        g = self.group(r, "Gives way to (click one to remove it)")
        box = tk.Frame(g, bg=BG)                                  # three to a line
        box.pack(side="left")
        for n, o in enumerate(c["gw"]):
            def drop(o=o):
                def fn(m):
                    m.get(c["id"])["gw"].remove(o)
                    m.touch(c["id"])
                self.edit(fn, "Give way removed")
            Tile(box, None, "", v.label(o), drop, lambda k, w, h, o=o: (k.create_image(18, h / 2, image=self.small("giveway")),
                 k.create_text(34, h / 2, text=v.label(o), fill=FG, font=(FONT, 9), anchor="w")), 120, 30).grid(row=n // 3, column=n % 3, padx=1, pady=1)
        Tile(g, "giveway", "Add", "Go through the movements that meet this one, or click one on the drawing", lambda: self.giveway_from(c["id"]), w=56).pack(side="left", padx=1)
        ops = [o for o in v.opposers(c) if o["id"] not in c["gw"] and not v.waited_for(c, o)]
        if ops:
            def all_(m):
                m.get(c["id"])["gw"] += [o["id"] for o in ops]
                m.touch(c["id"])
            Tile(g, "check", "Suggested", ("Gives way to what goes round the roundabout in front of it: " if v.circling(c) else "Gives way to the movements it crosses or joins: ") + ", ".join(v.label(o["id"]) for o in ops),
                 lambda: self.edit(all_, "Give way added"), w=62).pack(side="left", padx=1)
        if v.circling(c) and v.ring_left(v.lane(c["a"])[0]["j"]):
            Tile(g, "roundabout", "Roundabout", "Every entry to this roundabout gives way to what goes round in front of it. Entries with no phase letter lose their signals.",
                 lambda: self.whole_ring(v.lane(c["a"])[0]["j"]), w=68).pack(side="left", padx=1)
        aid = c["a"].split(".")[0]
        if v.priority(aid) and (v.side_roads(aid) or any(v.head_on(c, o) for o in v.owing(c))) and (any(v.owing(o) for o in v.kind("conn") if o["a"].split(".")[0] in v.crossroads(aid)) or v.lane(c["a"])[1]["sig"]):
            Tile(g, "priority", "Junction", "For a junction without signals: the side road gives way to the main road, and right turns to what they cross. Past street works, the way that swings out gives way. Lanes here with no phase letter lose their signals.",
                 lambda: self.priority(aid), w=62).pack(side="left", padx=1)
        if self.giving:
            self.give_row(c)
        if c["gw"] and not self.giving:
            tk.Label(self.row(), text="Gap acceptance starts from intercept %d and slope %.2f" % v.giveway(c), bg=BG, fg=DIM, font=(FONT, 8)).pack(side="left")

    def zone_panel(self, z):
        v = self.view
        self.title("Zone " + z["letter"], True)
        r = self.row()
        for end, way, t in (("in", "in", "Sends traffic into"), ("out", "out", "Takes traffic from")):
            g = self.group(r, t)
            for a in [a for a in v.kind("arm") if a["dir"] == way]:
                def put(a=a, end=end):
                    def fn(m):
                        x = m.get(z["id"])
                        x[end] = "" if x[end] == a["id"] else a["id"]
                        m.touch(z["id"])
                    self.edit(fn, "Zone %s" % z["letter"])
                Tile(g, "entry" if way == "in" else "exit", "Arm %d" % a["no"], a["name"], put, on=z[end] == a["id"], w=54).pack(side="left", padx=1)

    def ped_panel(self, p):
        v = self.view
        m_ = M.length(p["pts"]) / v.S
        self.title("Crossing P%d: %.1f m across, %.1f s to walk at %.1f m/s" % (p["no"], m_, m_ / M.WALK, M.WALK), True)
        def put(key, x, say):
            def fn(m):
                m.get(p["id"])[key] = x
                m.touch(p["id"])
            self.edit(fn, say)
        r = self.row()
        self.letters(r, "Phase", p["ph"], lambda x: put("ph", x, "Phase of P%d" % p["no"]))
        self.stepper(r, "Width of the crossing", p["w"], "m", 0.1, lambda x: put("w", x, "Width of P%d" % p["no"]), 1, 12, "%.1f", True).pack(side="left", anchor="n")
        r = self.row()
        tk.Label(r, image=self.small("ped"), bg=BG).pack(side="left", padx=(0, 6))
        for k, n in signals.PERIODS:
            on = k == signals.period(v)
            tk.Label(r, image=self.small(k), bg=ON if on else BG, padx=2).pack(side="left", padx=(0, 3))
            self.stepper(r, n + (", people/hr" if on else ""), signals.flow_in(v, p, k), "", 10, lambda x, k=k, n=n: self.edit(
                lambda m: signals.set_flow(m, m.get(p["id"]), k, x), n + " walkers set"), 0, 99999).pack(side="left", padx=(0, 10))

    def junc_panel(self, j):
        self.title("Junction %d, with %d arms" % (j["no"], len([a for a in self.view.kind("arm") if a["j"] == j["id"]])), True)
        def put(s):
            def fn(m):
                m.get(j["id"])["name"] = s
                m.touch(j["id"], False)
            self.edit(fn, "Name of junction %d" % j["no"])
        r = self.row()
        self.entry(r, "Name", j["name"], put, 40).pack(side="left", padx=(0, 12))
        Tile(r, "signals", "Signals", "Stages, intergreens, timings and results", lambda: self.open_signals(j["id"]), w=62).pack(side="left")

    def picture(self):
        """The model, or the selected item close up, in the window's own view."""
        c, v, s = self.canvas, self.view, self.selection
        c.delete("all")
        if not v.items:
            c.create_image(c.winfo_width() / 2, c.winfo_height() / 2, image=Tile.picture("app"))
            return
        ids = sorted(v.items, key=lambda i: "PAZJC".find(i[0]))
        if getattr(v, "drawn", None) is None:
            v.drawn = {i: v.shapes(i) for i in ids}               # the same until the drawing changes
        shapes = [x for i in ids for x in v.drawn[i]]
        aid = (s or "").split(".")[0]
        i = v.get(aid)
        if i and i["k"] == "arm":
            w = sum(l["w"] for l in i["lanes"]) + 8
            p = M.at(M.clean(i["pts"]), (12 if i["dir"] == "in" else 8) * v.S)[0]
            r = max(w, 17) * v.S
            box = [(p[0] - r, p[1] - r * 0.6), (p[0] + r, p[1] + r * 0.6)]
        else:
            pts = [p for x in (v.drawn[aid] if i else shapes) for p in x.get("pts", ())]
            if i and i["k"] == "junc":
                pts += [p for a in v.kind("arm") if a["j"] == aid for p in a["pts"][:1]]
            pad = 6 * v.S
            box = [(min(p[0] for p in pts) - pad, min(p[1] for p in pts) - pad), (max(p[0] for p in pts) + pad, max(p[1] for p in pts) + pad)]
        if i and i["k"] == "conn":                                # over the others, which often run along the same way
            strip = lambda o, rgb, w: {"t": "line", "tag": "", "pts": v.path(o)[0], "rgb": rgb, "w": w * v.S, "closed": False}
            shapes = shapes + [strip(o, (255, 150, 60), 0.5) for o in map(v.get, i["gw"]) if o and o["id"] != self.giving]
            shapes += [strip(v.get(self.giving), (255, 80, 70), 0.9)] if self.giving and v.get(self.giving) else []
            shapes += [strip(i, (255, 225, 0), 0.8)]
        self.unproject = paint_shapes(c, shapes, box, s)

    def canvas_click(self, e):
        if self.unproject and self.view.items:
            self.choose(self.view.hit(self.unproject(e.x, e.y)))

    def choose(self, iid):
        e = self.root.focus_get() if iid != self.selection else None
        if e and str(e).startswith(str(self.panel)) and getattr(e, "unsaved", None) and e.unsaved():
            e.put()                               # typed, but Enter not pressed yet
        if iid != self.selection:
            self.giving = None
        self.selection = iid
        self.show()

    # -- the tools --------------------------------------------------------------
    def press(self, k):
        if k in ("undo", "redo"):
            return self.job(lambda: (self.cad.stop_pick(), self.cad.undo(k == "redo"), self.sync(True)), k.capitalize())
        if k == "refresh":
            return self.edit(lambda m: None, "Everything is up to date")
        if k == "fit":
            return self.job(self.fit, "")
        if k == "check":
            return self.check()
        if k == "buildings":
            return self.buildings()
        if k == "signals":
            return self.open_signals()
        if k == "flows":
            return self.open_flows()
        if k == "animate":
            return self.open_animate()
        if k == "control":
            return self.open_control()
        if k == "report":
            return self.report()
        if k in PERIODS:
            def swap(m):
                if not m.kind("junc"):
                    raise ValueError("Draw some arms first.")
                signals.use(m, k)
            return self.edit(swap, PERIODS[k] + " shown: its own flows, stages and timings" + (
                ", with traffic x %g for growth" % round(signals.growth(self.view, k), 3) if signals.growth(self.view, k) != 1 else ""))
        if k == "results":
            on = not self.showing()
            def fn(m):
                if on and not any(j.get("sig", {}).get("stages") for j in m.kind("junc")):
                    raise ValueError("There are no stages yet. Open Signals and press Suggest.")
                for j in m.kind("junc"):
                    signals.plan(j)["show"] = on
                    m.touch(j["id"], False)
            return self.edit(fn, "Results drawn" if on else "Results cleared")
        if k == "only":
            return self.only()
        if k == "delete" and self.selection:
            s = self.selection
            return self.edit(lambda m: self.drop(m, s), "Deleted " + self.view.label(s))
        if k in ("lane_left", "lane_right") and self.view.lane(self.selection):
            return self.add_lane(self.selection, k, 0.0)
        if self.tool == k:
            return self.stop()
        self.start(k)

    @staticmethod
    def drop(m, iid):
        m.remove_lane(iid) if m.lane(iid) else m.remove(iid)

    def add_lane(self, ref, k, short):
        self.edit(lambda m: m.add_lane(ref, "L" if k.endswith("left") else "R", short), "Lane added")

    def light(self, k):
        for n, t in self.tiles.items():
            t.show(on=n == k or self.lit(n))
        self.tool = k
        self.options()

    def lit(self, n):
        """Tiles that stay lit: what is shown, not the tool in use."""
        return n == signals.period(self.view) if n in PERIODS else n == "results" and self.showing() or n == "check" and self.checking or n == "buildings" and self.siting or n == "only" and bool(self.hidden(self.view))

    def showing(self): return any(j.get("sig", {}).get("show") for j in self.view.kind("junc"))

    def stop(self):
        self.pick = self.pick_mode = None
        self.site and self.site.dropped()
        self.light(None)
        self.message("")
        self.job(self.cad.stop_pick, "")

    def start(self, k):
        """Begin a tool: its picks happen in CADCraft and it repeats until Esc or its button again."""
        self.light(k)
        lane = "Click a lane"
        if k == "trace":
            self.ask("points", ["Click the nearside kerb at the stop line", "Click the next lane edge, across the stop line",
                                "Click the next lane edge, or press Enter after the last one"], True, self.traced)
        elif k in ("entry", "exit", "both"):
            what = {"entry": "the nearside kerb at the stop line", "exit": "the nearside kerb where the exit starts",
                    "both": "the centre line at the junction"}[k]
            self.ask("points", ["Click " + what, "Click along the road, away from the junction",
                                "Click further along to follow a bend, or press Enter to finish"], True, lambda p: self.placed(k, p))
        elif k == "connect":
            self.ask("two", ["Click the lane traffic leaves", "Click the lane it goes to"], False, self.connect)
        elif k == "giveway":
            self.ask("two", ["Click the movement that gives way", "Click the movement it gives way to"], False, self.giveway)
        elif k == "weave":
            self.ask("one", ["Click the connector to mark or clear as weaving"], False, self.weave)
        elif k == "zone":
            self.ask("one", ["Click beside the outer end of an arm"], False, lambda p: self.edit(lambda m: m.add_zone(p[0]), "Zone added", k))
        elif k == "ped":
            self.ask("two", ["Click the middle of the crossing at one kerb", "Click it at the other kerb"], True,
                     lambda p: self.edit(lambda m: m.add_ped(p[0], p[1]), "Crossing added", k))
        elif k == "split":
            self.ask("one", ["Click a lane where the middle of the new junction goes"], False, lambda p: self.on_item(p[0], ("lane",), lambda s: self.split(s, p[0])))
        elif k == "junction":
            self.ask("one", ["Click where the junction's label goes"], False, lambda p: self.edit(lambda m: m.add_junction(p[0]), "Junction added", k))
        elif k == "delete":
            self.ask("one", ["Click the item to delete"], False, lambda p: self.on_item(p[0], None, lambda s: self.edit(
                lambda m: self.drop(m, s), "Deleted " + self.view.label(s), k)))
        else:
            self.ask("one", [lane], False, lambda p: self.on_item(p[0], ("lane",), lambda s: self.edit(
                lambda m: m.add_lane(s, "L" if k.endswith("left") else "R", self.flare if k.startswith("short") else 0.0), "Lane added", k)))

    def ask(self, mode, prompts, snap, done):
        self.message(prompts[0])
        self.pick_mode = mode
        self.options()
        self.prompt, self.cad.prompt = prompts[0], ""      # shown already: only the next one may replace what is said now
        token = self.pick = (self.tool, done)
        def go():
            st = self.cad.state()
            if st["busy"]:                                 # perhaps a pick left by a window that has gone
                self.cad.stop_pick()
                st = self.cad.state()
            self.sync(st=st)                               # the clicks are looked up in the model, so it has to be read
            self.cad.start_pick(mode, prompts, snap, st)
        self.job(go, "", lambda ok: ok or self.pick is not token or self.stop())

    def picked(self, pts):
        """The worker found the pick finished."""
        done = self.pick[1] if self.pick else None
        self.pick = self.pick_mode = None
        if not pts:
            self.light(None)
            self.site and self.site.dropped()
            return self.message("")
        done and done(pts)
        if self.pick is None and self.pick_mode is None:
            self.options()

    def on_item(self, p, kinds, fn):
        s = self.view.hit(p, kinds) if kinds else self.view.hit(p)
        if s:
            return fn(s)
        self.again("There is nothing of the model there. Try again." if not kinds else "That is not a lane. Click inside one.")

    def again(self, why):
        k = self.tool
        if k in self.tiles:
            self.start(k)
        self.message(why, True)

    def traced(self, edges):
        if len(edges) < 2:
            return self.again("A lane needs two edges. Click the kerb, then the lane line.")
        self.ask("points", ["Now click along the road, away from the junction", "Click further along to follow a bend, or press Enter to finish"],
                 True, lambda back: self.edit(lambda m: self.trace_arm(m, edges, back, self.way), "Arm added, with its lane widths measured", "trace"))
        self.message("%d lane%s measured. Now click along the road, away from the junction, then press Enter." % (len(edges) - 1, "s" * (len(edges) > 2)))

    @staticmethod
    def trace_arm(m, edges, back, way):
        arm = m.trace(edges, back, "out" if way == "out" else "in")
        if way == "join":
            m.set_join(arm["id"])

    def placed(self, k, pts):
        if len(M.clean(pts)) < 2:
            return self.again("Click a second point, away from the junction.")
        n, w = self.count, self.width
        def fn(m):
            if k != "both":
                return m.add_arm(pts, "in" if k == "entry" else "out", [w] * n)
            m.add_arm(pts, "in", [w] * n, o0=-n * w)
            m.add_arm(pts, "out", [w], o0=-w)
        self.edit(fn, "Arm added", k)

    def connect(self, p):
        if len(p) < 2:
            return self.again("Click two lanes.")
        a, b = self.view.hit(p[0], ("lane",)), self.view.hit(p[1], ("lane",))
        if not a or not b:
            return self.again("The %s click was not on a lane. Click inside the lane or its number." % ("first" if not a else "second"))
        say = "Connected %s to %s" % (self.view.label(a), self.view.label(b))
        if self.route == "auto":
            return self.edit(lambda m: m.add_conn(a, b), say, "connect")
        try:
            copy.deepcopy(self.view).add_conn(a, b)           # said before the path is drawn, not after
        except ValueError as e:
            return self.again(str(e))
        self.ask("points", self.PATH, False, lambda via: self.edit(lambda m: m.set_via(m.add_conn(a, b)["id"], via), say + ", along your path", "connect"))

    PATH = ["Click where the path goes after the stop line", "Click further along it, or press Enter to finish",
            "Click further along it, or press Enter to finish"]

    def draw_path(self, cid):
        self.light(None)
        self.ask("points", self.PATH, False, lambda via: self.edit(lambda m: m.set_via(cid, via), "Path drawn"))

    def split(self, ref, p):
        aid, test = ref.split(".")[0], copy.deepcopy(self.view)
        try:
            new, jid, made = test.split(aid, p, self.room)
        except ValueError as e:
            return self.again(str(e))
        a, j = test.get(aid), test.get(jid)
        self.edit(lambda m: m.split(aid, p, self.room), "Arm %d split: arm %d leads up to %s%s" % (a["no"], test.get(new)["no"], "a new junction, " * made + "J%d" % j["no"],
                  ". Click the other side of the road too, if it has one" if made else ", shared with the other side of the road"), "split")

    def move_end(self, ref, end):
        self.light(None)
        def done(p):
            test = copy.deepcopy(self.view)
            try:
                far, lost = test.move_end(ref, p[0])
            except ValueError as e:
                return self.message(str(e), True)
            a = test.get(ref.split(".")[0])
            way = ("forwards" if far > 0 else "back") if a["dir"] == "in" else "closer to the junction" if far > 0 else "further from the junction"
            self.edit(lambda m: m.move_end(ref, p[0]), "Arm %d: moved %s %.1f m %s%s" % (a["no"], end, abs(far), way, self.paths(lost)))
        self.ask("one", ["Click where the exit should start" if end == "where it starts" else "Click where %s should be" % end.replace("its", "the")], True, done)

    @staticmethod
    def paths(lost): return ". %d hand drawn path%s automatic again" % (lost, " is" if lost == 1 else "s are") if lost else ""

    def redraw_arm(self, aid, end):
        self.light(None)
        a = self.view.get(aid)
        def done(p):
            test = copy.deepcopy(self.view)
            try:
                lost = test.redraw_arm(aid, p)
            except ValueError as e:
                return self.message(str(e), True)
            self.edit(lambda m: m.redraw_arm(aid, p), "Arm %d redrawn%s" % (a["no"], self.paths(lost)))
        edge = "the nearside edge of its first full length lane" if a["lanes"][0]["short"] else "the nearside kerb"
        self.ask("points", ["Arm %d: click %s at %s" % (a["no"], edge, end), "Click along the road, away from the junction",
                            "Click further along to follow a bend, or press Enter to finish"], True, done)

    def giveway(self, p):
        ids = [self.view.hit(x, ("conn",)) for x in p]
        if len(ids) < 2 or None in ids or ids[0] == ids[1]:
            return self.again("Click two different connectors: the one giving way, then the other.")
        self.set_giveway(ids[0], ids[1], "giveway")

    def whole_ring(self, jid):
        n, dark = copy.deepcopy(self.view).give_ways(jid)
        self.edit(lambda m: m.give_ways(jid), "%d movements give way at the roundabout%s" % (
            n, ". Signals taken off lane%s %s, which had no phase" % ("s" * (len(dark) > 1), ", ".join(map(self.view.label, dark))) if dark else ""))

    def priority(self, aid, pri=None):
        n, dark = copy.deepcopy(self.view).set_priority(aid, pri)
        self.edit(lambda m: m.set_priority(aid, pri), "%s%d movement%s give%s way%s" % (
            "Arm %d is the %s road. " % (self.view.get(aid)["no"], pri) if pri else "", n, "s" * (n != 1), "s" * (n == 1),
            ". Signals taken off lane%s %s, which had no phase" % ("s" * (len(dark) > 1), ", ".join(map(self.view.label, dark))) if dark else ""))

    def giveway_from(self, cid):
        self.light(None)
        c = self.view.get(cid)
        ids = [o["id"] for o in self.view.meets(c)]
        want = [o["id"] for o in self.view.opposers(c)]
        self.giving = next((i for i in want + ids if i in ids and i not in c["gw"]), ids[0] if ids else None)
        self.built = None
        self.show()
        self.ask("one", ["Step through with the arrows, or click the movement this one gives way to"], False, lambda p: self.on_conn(p, lambda o: self.set_giveway(cid, o, None)))

    def on_conn(self, p, fn):
        o = self.view.hit(p[0], ("conn",))
        fn(o) if o else self.message("That is not a connector.", True)

    def set_giveway(self, a, b, again):
        def fn(m):
            if a == b:
                raise ValueError("A movement cannot give way to itself.")
            if m.lane(m.get(a)["a"])[0].get("join"):
                raise ValueError("Lane %s only joins others, so it has nowhere to give way. Turn Only joins off first." % m.label(m.get(a)["a"]))
            gw = m.get(a)["gw"]
            gw.remove(b) if b in gw else gw.append(b)
            m.touch(a)
        self.edit(fn, "%s gives way to %s" % (self.view.label(a), self.view.label(b)) if b not in self.view.get(a)["gw"] else "Give way removed", again)

    def weave(self, p):
        c = self.view.hit(p[0], ("conn",))
        if not c:
            return self.again("That is not a connector.")
        def fn(m):
            m.get(c)["weave"] = not m.get(c)["weave"]
            m.touch(c)
        self.edit(fn, "Weaving changed", "weave")

    def measure(self, done):
        self.light(None)
        self.ask("two", ["Click one edge", "Click the other edge"], True,
                 lambda p: done(M.dist(p[0], p[1]) / self.view.S) if len(p) == 2 else self.message("Click two points.", True))

    def check(self):
        """The Check button: the model check in the panel, or back to the checklist if it is showing."""
        self.checking, self.siting = not self.checking or bool(self.selection), False
        self.choose(None)

    def buildings(self):
        """The Buildings button: its page in the panel, or back to the checklist."""
        if not self.site:
            import site_panel
            self.site = site_panel.Site(self)
        self.siting, self.checking = not self.siting or bool(self.selection), False
        self.choose(None)

    def check_list(self):
        """What the check found, worst first. It follows the drawing, so a line goes when it is put right."""
        rows = self.view.check()
        self.title("Model check: %d to look at. Click a line to see it on the drawing." % len(rows) if rows else "Model check: nothing to put right.")
        f = tk.Frame(self.panel, bg=BG)
        f.pack(fill="both", expand=True)
        c = tk.Canvas(f, bg=BG, highlightthickness=0, height=60)
        bar = tk.Scrollbar(f, command=c.yview)
        c.configure(yscrollcommand=bar.set)
        c.pack(side="left", fill="both", expand=True)
        def draw(_=None):
            c.delete("all")
            W, y = c.winfo_width(), 0
            for n, (lvl, iid, words) in enumerate(rows):
                t = c.create_text(30, y + 6, text=words, fill=FG, font=(FONT, 9), anchor="nw", width=W - 42, tags="row%d" % n)
                h = c.bbox(t)[3] - y + 6
                c.tag_lower(c.create_rectangle(0, y, W - 3, y + h, fill=TILE, outline="", tags=("row%d" % n, "back%d" % n)), t)
                c.create_oval(9, y + h / 2 - 6, 21, y + h / 2 + 6, fill=("#4696f0", "#ffaa00", "#e5503c")[lvl], outline="", tags="row%d" % n)
                if iid:
                    c.tag_bind("row%d" % n, "<Enter>", lambda e, n=n: (c.itemconfigure("back%d" % n, fill=HOVER), c.configure(cursor="hand2")))
                    c.tag_bind("row%d" % n, "<Leave>", lambda e, n=n: (c.itemconfigure("back%d" % n, fill=TILE), c.configure(cursor="")))
                    c.tag_bind("row%d" % n, "<ButtonRelease-1>", lambda e, i=iid: self.goto(i))
                y += h + 2
            c.configure(scrollregion=(0, 0, W, y))
            more = y > c.winfo_height()
            if more != bool(bar.winfo_manager()):
                bar.pack(side="right", fill="y", before=c) if more else bar.pack_forget()
            c.yview_moveto(self.check_at if more else 0)
        def wheel(d):
            if bar.winfo_manager():
                c.yview_scroll(d, "units")
                self.check_at = c.yview()[0]
        c.configure(yscrollincrement=28)
        bar.configure(command=lambda *a: (c.yview(*a), setattr(self, "check_at", c.yview()[0])))
        c.bind("<Configure>", draw)
        c.bind("<Button-4>", lambda e: wheel(-1))
        c.bind("<Button-5>", lambda e: wheel(1))
        c.bind("<MouseWheel>", lambda e: wheel(-1 if e.delta > 0 else 1))

    def report(self, parent=None):
        if not self.view.kind("arm"):
            return self.message("There is nothing to report yet.", True)
        dwg = (self.doc[1] or "") if self.doc else ""
        name = os.path.splitext(os.path.basename(dwg or (self.doc[2] if self.doc else "") or "Drawing"))[0]
        path = filebox.save_file(parent or self.root, "Save the report", filebox.PDF, name + " traffic report", os.path.dirname(dwg))
        if not path:
            return
        try:
            report.write(self.view, path, name)
        except OSError as e:
            return self.message("The report could not be saved: %s" % e.strerror, True)
        self.reported, self.built = bare(self.view.items), None
        self.show()
        self.message("Report saved: " + path)
        show_file(path)

    def open_signals(self, jid=None):
        import signals_window
        if self.signals and self.signals.alive():
            self.signals.raise_(jid)
        else:
            self.signals = signals_window.Signals(self, jid)

    def open_animate(self):
        import anim_window
        i = self.view.get((self.selection or "").split(".")[0])
        jid = i and (i["id"] if i["k"] == "junc" else i.get("j"))
        if self.anim and self.anim.alive():
            self.anim.raise_(jid)
        else:
            self.anim = anim_window.Animate(self, jid)

    def open_control(self, jid=None):
        import control_window
        if not jid:
            i = self.view.get((self.selection or "").split(".")[0])
            jid = i and (i["id"] if i["k"] == "junc" else i.get("j"))
        if self.control and self.control.alive():
            self.control.raise_(jid)
        else:
            self.control = control_window.Control(self, jid)

    def open_flows(self):
        import flows_window
        if self.flows and self.flows.alive():
            self.flows.top.lift()
        else:
            self.flows = flows_window.Flows(self)

    def goto(self, iid):
        self.choose(iid)
        v, aid = self.view, iid.split(".")[0]
        if not v.get(aid):
            return
        pts = v.path(v.get(aid))[0] if v.get(aid)["k"] == "conn" else [v.lane_end(iid, v.lane(iid)[0]["dir"] == "in")[0]] \
            if v.lane(iid) else [v.shapes(aid)[0]["pts"][0]]
        p = pts[len(pts) // 2]
        self.job(lambda: self.cad.zoom(p[0], p[1], 50 * v.S), "")

    def fit(self):
        pts = [p for i in self.model.items for s in self.model.shapes(i) for p in s.get("pts", ())]
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            self.cad.zoom((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 1.1 * max(max(ys) - min(ys), (max(xs) - min(xs)) * 0.75, 10 * self.model.S))

    # -- the worker: everything that talks to CADCraft --------------------------
    def post(self, fn, *a): self.posts.put((fn, a))

    def pump(self):
        try:
            while True:
                fn, a = self.posts.get_nowait()
                fn(*a)
        except queue.Empty:
            pass
        except Exception:
            traceback.print_exc()
        self.root.after(15, self.pump)

    def job(self, fn, label, after=None): self.jobs.put((fn, label, after))

    @staticmethod
    def hidden(m):
        """The layers that Model Only has turned off. The junctions keep the list, so it is saved with the drawing."""
        return next((j["hid"] for j in m.kind("junc") if j.get("hid")), [])

    def only(self):
        on = not self.hidden(self.view)
        def fn(m):
            if not m.kind("junc"):
                raise ValueError("Draw some arms first: there is no traffic model to show by itself.")
            names = self.cad.others() if on else self.hidden(m)
            if on and not names:
                raise ValueError("Every other layer is off already.")
            for j in m.kind("junc"):
                j["hid"] = names if on else []
                m.touch(j["id"], False)
            self.also = self.cad.layers(names, not on)
        self.edit(fn, "Only the traffic model is showing. Press Model Only again for the rest." if on else "The other layers are back on")

    def edit(self, fn, label, again=None):
        """Change the model and draw it: one undo step. again: the tool to carry on with."""
        self.built = None                         # what was typed may be refused, so show the panel again after it
        def go():
            st = self.cad.state()
            if st["busy"]:
                self.cad.stop_pick()
                st = self.cad.state()
            self.sync(st=st)
            got = None
            try:
                if self.moved:
                    self.model.tidy(self.moved)
                hid = self.hidden(self.model)
                self.also = ""
                fn(self.model)
                if hid and not self.model.kind("junc"):     # nothing is left to remember them by
                    self.also = self.cad.layers(hid, True)
                if signals.same(self.model):                # whatever changed, they stay at one cycle time
                    signals.Net(self.model).level(getattr(self.model, "lead", None))
                got = self.cad.draw(self.model, signals.drawn(self.model), self.also)
            finally:
                self.sync(True, got=got)
        self.job(go, label, lambda ok: again and self.tool == again and self.start_again(again, ok))

    def start_again(self, k, ok):
        keep = self.say.cget("text")
        self.start(k)
        if not ok:
            self.message(keep, True)

    def sync(self, force=False, st=None, got=None):
        """Read the model again when the drawing, or which drawing it is, has changed. got: just read already."""
        if not force:
            st = st or self.cad.state()
            if st["doc"] == self.doc and st["rev"] == self.rev:
                return
        scale, found = got or self.cad.read_all()
        m = M.Model(scale)
        self.moved = m.load(found)
        self.model = m
        st2 = self.cad.state() if force else st      # as it was before reading, so that no change is missed
        self.doc, self.rev = st2["doc"], st2["rev"]
        if force:
            self.sel = st2["sel"]              # drawing it again is not a click
        view = copy.deepcopy(m)
        view.tidy(self.moved)                  # shown as it will be after Refresh
        self.post(self.fresh, view, len(self.moved), st2["title"])

    def fresh(self, view, moved, title):
        self.view = view
        self.tiles["refresh"].show(icon="refresh_on" if moved else "refresh")
        for n in ("results", "only", *PERIODS):
            self.tiles[n].show(on=self.lit(n))
        self.root.title("Traffic Model - " + title)
        if self.signals and self.signals.alive():
            self.signals.fresh()
        if self.flows and self.flows.alive():
            self.flows.fresh()
        if self.anim and self.anim.alive():
            self.anim.fresh()
        if self.control and self.control.alive():
            self.control.fresh()
        if self.waiting:
            return                                # a number is being changed: its own edit will bring this round again
        self.show()

    def connected(self, ok, why=""):
        if ok != self.online or why:
            self.online = ok
            self.status.configure(text="Linked to CADCraft on " + self.cad.connect if ok else why or
                                  "Waiting for CADCraft on %s. Start it from the Mini Signals ribbon, or with --control %s" %
                                  (self.cad.connect, self.cad.connect.split(":")[-1]), fg="#7fd6a0" if ok else "#ffb300")

    def work(self):
        while True:
            try:
                fn, label, after = self.jobs.get(timeout=0.04 if self.pick else 0.5)
            except queue.Empty:
                self.idle()
                continue
            ok = True
            try:
                fn()
                if label:
                    self.post(self.message, label)
            except Exception as e:
                ok = False
                self.post(self.message, str(e), True)
                if not isinstance(e, ValueError):
                    traceback.print_exc()
                    self.cad.close()
            if after:
                self.post(after, ok)

    def idle(self):
        try:
            if not self.pick and not cad.port_open(self.cad.connect):
                self.cad.close()
                self.doc = None
                return self.post(self.connected, False)
            if self.pick and self.jobs.empty():
                token = self.pick
                pts = self.cad.finished()
                if pts is not None and self.pick is token:
                    self.post(self.picked, pts)
                    while self.pick is token:          # until the window has taken it
                        threading.Event().wait(0.02)
                elif self.cad.prompt and self.cad.prompt != self.prompt:   # say what CADCraft is asking for
                    self.prompt = self.cad.prompt
                    self.post(self.message, self.prompt)
                return
            st = self.cad.state()
            self.post(self.connected, True)
            if st["busy"]:
                if self.doc is None and self.prompt != st["prompt"]:         # nothing can be read until it has finished
                    self.prompt = st["prompt"]
                    self.post(self.message, "CADCraft is waiting at \"%s\". Press Esc there, and the model will be read." % st["prompt"].strip().rstrip(":"), True)
                return
            if self.doc is None and self.prompt:
                self.prompt = ""
                self.post(self.message, "")
            self.sync(st=st)
            if st["sel"] != self.sel:
                new = [h for h in st["sel"] if h not in (self.sel or ())]
                self.sel = st["sel"]
                if new:                                # clicks add to the selection; the object clicked comes first
                    tag = self.cad.tags.get(new[0])
                    if tag:
                        self.post(self.choose, tag[4:] if tag.startswith("RES.") else tag)
        except Exception as e:
            self.cad.close()
            self.post(self.connected, False, str(e)[:120])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--connect", default="127.0.0.1:7979")
    ap.add_argument("--cli", default="")
    ap.add_argument("--from-ribbon", action="store_true", help="started by Mini Signals, which sends a line to bring the window to the front")
    ap.add_argument("--beside", default="", help="X,Y: where to open, or as near as the screen allows")
    a = ap.parse_args()
    sys.setswitchinterval(0.002)                  # so that work in the background gives way to the window sooner
    root = tk.Tk(className="TrafficModel")
    app = App(root, cad.Cad(a.cli or cad.find_cli(), a.connect))
    if a.beside:
        root.update_idletasks()
        x, y = (int(v) for v in a.beside.split(","))
        root.geometry("+%d+%d" % (max(0, min(x, root.winfo_screenwidth() - root.winfo_reqwidth() - 20)),
                                    max(0, min(y, root.winfo_screenheight() - root.winfo_height() - 80))))
    def leave():
        picking, app.pick, done = app.pick, None, threading.Event()
        def end():                                    # by the worker, so that nothing else is being asked at the time
            try:
                app.cad.stop_pick() if picking else app.cad.snaps_back()
            finally:
                app.cad.close()
                done.set()
        app.job(end, "")
        done.wait(3)
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", leave)
    if a.from_ribbon and sys.stdin:
        asked = []
        def listen():
            for _line in sys.stdin:
                asked.append(1)
        def look():
            if asked:
                asked.clear()
                root.deiconify()
                root.lift()
                root.focus_force()
            root.after(200, look)
        threading.Thread(target=listen, daemon=True).start()
        look()
    root.mainloop()


if __name__ == "__main__":
    main()
