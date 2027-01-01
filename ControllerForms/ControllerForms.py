#!/usr/bin/env python3
"""Controller Forms: fill in the ITS1827E controller specification from a CADCraft drawing and its traffic model.

The forms are not part of Mini Signals: download them from the publisher and show this window where they are.
Mini Signals opens it from the Tables and Schedules tab. On its own: python3 ControllerForms.py [--connect 127.0.0.1:7979]
"""
import argparse
import copy
import csv
import datetime
import json
import os
import queue
import re
import shutil
import sys
import tempfile
import threading
import time
import tkinter as tk
import traceback
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "TrafficModel"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Shared"))
import cad
import filebox
import keys
import model as M
from TrafficModel import BAR, BG, DIM, FG, FONT, HOVER, TILE, Tile, Tip, show_file

import book
import forms
import gather
import update
import usual
import usual_page

SETTINGS = os.path.join(HERE, "settings.json")
MINE = ("customer", "authority", "initials", "engineer", "phone", "email", "supply", "dim", "council")   # the same from one site to the next
TIPS = {"site": "It is put on every form.", "authority": "It is put on every form.", "issue": "The issue of the forms, such as 1 or A.",
        "spec": "The issue of the whole specification.", "initials": "They go at the foot of each form that is filled in.",
        "comms": "Provider, type, and number or IP address.",
        "limit": "It goes on Form IX for each pair of phases that has an intergreen on Form VIII."}


def settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def keep(d):
    try:
        with open(SETTINGS + ".part", "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        os.replace(SETTINGS + ".part", SETTINGS)
    except OSError:
        pass                                              # a read-only folder: it asks again next time


def box(pts, least=0.0):
    """The box round some points, or None if there are none. least: how wide it has to be."""
    if not pts:
        return None
    x, y = [p[0] for p in pts], [p[1] for p in pts]
    if max(x) - min(x) <= least or max(y) <= min(y):
        raise RuntimeError("That box is too small. Press Layout area, click the top left corner, then move down and right and click again.")
    return (min(x), min(y), max(x), max(y))


def frame(area):
    """The part of the drawing to show: the area, widened to the shape of the form's space if it has another."""
    x0, y0, x1, y1 = area
    w, h = x1 - x0, y1 - y0
    gx, gy = max(0.0, (h * forms.LAYOUT - w) / 2), max(0.0, (w / forms.LAYOUT - h) / 2)
    return [[x0 - gx, y0 - gy], [x1 + gx, y1 + gy]]


class Drawing:
    """What CADCraft has open. It is only read: nothing on it is changed, apart from a box that is there while an area is picked."""
    def __init__(self, c, root=None):
        self.c, self.root = c, root or os.path.dirname(HERE)

    def read(self):
        c = self.c
        st = c.state()
        if not st["doc"]:
            raise RuntimeError("Open a drawing in CADCraft first.")
        if st["busy"]:
            raise RuntimeError("CADCraft is in the middle of a command. Finish it, or press Esc there, then press Read again.")
        self.path, self.title = st["doc"][1] or "", st["title"]
        def slash(*p): return cad.q(os.path.join(self.root, *p).replace("\\", "/"))
        if c.lisp('(if ms-ph-rows "Y" "N")') != "Y":
            self.load(slash)
        c.lisp("(load %s)" % slash("ControllerForms", "ControllerForms.lsp"))
        text = c.lisp("(cf-dump)")
        if text == "OLD":                                 # CADCraft has the commands of an earlier Mini Signals loaded
            self.load(slash)
            text = c.lisp("(cf-dump)")
        self.d = gather.read(text)
        if c.lisp('(if mod-dump "Y" "N")') != "Y":
            c.lisp("(load %s)" % slash("TrafficModel", "TrafficModel.lsp"))
        scale, found = c.parse(c.lisp(c.DUMP))
        self.m = M.Model(scale)
        self.m.load(found)
        self.jids = [j["id"] for j in sorted(self.m.kind("junc"), key=lambda j: j["no"]) if any(a["j"] == j["id"] for a in self.m.kind("arm"))]
        self.entries()

    def load(self, slash):
        self.c.lisp("(setq *MS-ROOT* %s)" % cad.q(self.root.replace("\\", "/") + "/"))
        self.c.lisp("(load %s)" % slash("CADCraft", "MiniSignals.lsp"))

    def entries(self):
        """The title block's entries, and the numbers in the stage boxes."""
        self.block, self.tags = {}, {}
        names = [n for n in self.c.lisp('(cf-frames)').split("|") if n]
        if not names:
            return
        d = tempfile.mkdtemp(prefix="ms-forms-")
        try:
            f = os.path.join(d, "blocks.csv")
            self.c.run("dataextraction", blocks=",".join(names), combine=False, file=f)
            with open(f, encoding="utf-8-sig", newline="") as h:
                for r in csv.DictReader(h):
                    if r.get("Name") == "Stage_Block":
                        self.tags[r["Handle"]] = r.get("STAGE#") or ""
                    else:
                        for k, v in r.items():
                            if v and v.strip() and not self.block.get(k):
                                self.block[k] = v.strip()
        finally:
            shutil.rmtree(d, ignore_errors=True)

    # -- an area picked on the drawing
    def pick_area(self, stop):
        """Ask in CADCraft for a box: (x0, y0, x1, y1), or None if it was given up. stop(): whether to give it up."""
        c = self.c
        if c.state()["busy"]:
            raise RuntimeError("CADCraft is in the middle of a command. Finish it, or press Esc there, then press Layout area again.")
        c.lisp("(load %s)" % cad.q(os.path.join(self.root, "ControllerForms", "ControllerForms.lsp").replace("\\", "/")))
        tab = c.lisp('(getvar "ctab")')
        if tab.upper() != "MODEL":
            c.run("layout.set", name="Model")
        try:
            if os.path.exists(c.out):
                os.remove(c.out)
            c.osmode = int(float(c.lisp('(progn (setq *CF-E* nil *CF-SHAPE* %s *CF-OUT* %s cf-os (itoa (getvar "osmode"))) (setvar "osmode" 0) cf-os)' % (forms.LAYOUT, cad.q(c.out.replace("\\", "/"))))))
            c.tool("command_line", text="CFAREA")
            c.asked = time.monotonic()
            while True:
                got = c.finished()                        # it puts the object snaps back
                if got is not None:
                    return box(got, 2 * self.m.S)
                if stop():
                    c.stop_pick()
                    return None
                time.sleep(0.05)
        finally:
            if c.osmode:
                c.snaps_back()
            c.lisp("(progn (cf-area-off) (cf-area-end))") # after Esc or Stop the box is still there
            if tab.upper() != "MODEL":
                c.run("layout.set", name=tab)

    def spec(self, jid): return gather.spec(self.d, self.m if jid else None, jid, self.tags, self.block)

    def pictures(self, sp, folder):
        """(the site layout, {stage: picture}) as PNG files."""
        want = {s["no"]: s["window"] for s in sp["stages"] if s.get("window")}
        if not sp.get("area") and not want:
            return None, {}
        tab = self.c.lisp('(getvar "ctab")')
        if tab.upper() != "MODEL":
            self.c.run("layout.set", name="Model")
        try:
            lay, out = None, {}
            if sp.get("area"):
                lay = os.path.join(folder, "layout.png")
                self.c.tool("render", window=frame(sp["area"]), width=2400, height=round(2400 / forms.LAYOUT), background="white", path=lay)
            for n, (a, b) in want.items():
                g = (b[0] - a[0]) * 0.01
                out[n] = os.path.join(folder, "stage%d.png" % n)
                self.c.tool("render", window=[[a[0] + g, a[1] + g], [b[0] - g, b[1] - g]], width=320, height=320, background="white", path=out[n])
            return lay, out
        finally:
            if tab.upper() != "MODEL":
                self.c.run("layout.set", name=tab)


def make(drawing, sp, details, blank, path, off=(), hide=(), spare=(), jid=None):
    """Fill in a copy of the blank forms; returns what forms.fill says."""
    if os.path.exists(path) and os.path.samefile(path, blank):
        raise RuntimeError("That is the blank set of forms. Save under another name.")
    b = book.Book(blank)
    wrong = forms.known(b)
    if wrong:
        raise RuntimeError(wrong)
    folder = tempfile.mkdtemp(prefix="ms-forms-")
    try:
        lay, wins = drawing.pictures(sp, folder)
        r = forms.fill(b, sp, details, lay, wins, drawing.title, off, hide, spare)
        b.keep(update.record(b, jid or ""))
        b.save(path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    r["text"] = forms.report(r, details, drawing.title)
    with open(os.path.splitext(path)[0] + " - notes.txt", "w", encoding="utf-8") as f:
        f.write(r["text"])
    return r


def in_use(path):
    """Whether Excel or LibreOffice has a workbook open."""
    d, n = os.path.split(path)
    return any(os.path.exists(os.path.join(d, x)) for x in ("~$" + n, "~$" + n[2:], ".~lock.%s#" % n))


def compare(sp, details, blank, path):
    """(the junction a filled-in workbook is for, or None if it does not say; its site name; what update.differ says)"""
    if os.path.samefile(path, blank):
        raise RuntimeError("That is the blank set of forms. Choose a workbook that has been filled in.")
    b = book.Book(path)
    wrong = forms.known(b, False)
    if wrong:
        raise RuntimeError(wrong)
    return (b.record() or {}).get("junction"), b.sheets["Form I"].text("M6"), update.differ(b, book.Book(blank), sp, details)


def make_one(drawing, sp, details, blank, path, only, jid=None):
    """Fill in one section again in a filled-in workbook, keeping the one before beside it; returns what update.update says."""
    if in_use(path):
        raise RuntimeError("%s is open in Excel or LibreOffice. Save and close it there first." % os.path.basename(path))
    b = book.Book(path)
    folder = tempfile.mkdtemp(prefix="ms-forms-")
    try:
        want = dict(sp, area=sp.get("area") if only == "Form IV" else None, stages=sp["stages"] if only in ("Form V", "Form XXXIII") else [])
        lay, wins = drawing.pictures(want, folder)
        r = update.update(b, book.Book(blank), sp, details, only, jid or "", lay, wins, drawing.title)
        if r["changed"] or r["pictures"]:
            root = os.path.splitext(path)[0]
            shutil.copy2(path, root + " - previous.xlsx")
            try:
                b.save(path)
            except PermissionError:
                raise RuntimeError("%s could not be saved. If it is open in Excel, close it there first." % os.path.basename(path))
            finally:
                if os.path.exists(path + ".part"):
                    os.remove(path + ".part")
            with open(root + " - notes.txt", "a", encoding="utf-8") as f:
                f.write(update.report(r, only, datetime.datetime.now().strftime("%d/%m/%Y %H:%M")))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return r


class One(tk.Toplevel):
    """Choose which section of a filled-in workbook to fill in again."""
    def __init__(self, app, path, junction, name, new):
        super().__init__(app.root, bg=BG)
        self.app, self.path, self.sec, self.rows = app, path, None, {}
        self.title("Update one form")
        self.transient(app.root)
        top = tk.Frame(self, bg=BAR)
        top.pack(fill="x")
        Tile(top, "cf-forms", "Workbook", "Choose another filled-in workbook", self.other, w=72).pack(side="left", padx=(8, 4), pady=6)
        self.go = Tile(top, "cf-one", "Update", "Fill in the chosen form again, and leave the rest alone", self.update_it)
        self.go.pack(side="left", padx=4, pady=6)
        tk.Label(top, text=os.path.basename(path) + ("\n" + name if name else ""), bg=BAR, fg=FG, font=(FONT, 9), anchor="w", justify="left", wraplength=330).pack(side="left", padx=8)
        if junction is not None and junction != (app.jid or ""):
            tk.Label(self, text="This workbook was filled in for another junction. Check that it is the right one.", bg=BG, fg="#ff9a8a", font=(FONT, 9)).pack(fill="x", padx=10, pady=(6, 0))
        g = tk.Frame(self, bg=TILE)
        g.pack(fill="both", expand=True, padx=10, pady=8)
        for i, s in enumerate(x for x in forms.SECTIONS if x in app.table.have or new.get(x)):
            bg = "#333943" if i % 2 else TILE
            say, col = {True: ("needs updating", "#ffd27a"), False: ("up to date", DIM)}.get(new.get(s), ("notes" if s == "Form III" else "picture, not compared", DIM))
            row = tk.Frame(g, bg=bg, cursor="hand2")
            row.pack(fill="x")
            for t, w, fg in ((s, 11, FG), (forms.SECTIONS[s], 24, FG), (say, 22, col)):
                tk.Label(row, text=t, width=w, anchor="w", bg=bg, fg=fg, font=(FONT, 9), padx=6, pady=3).pack(side="left")
            for w in (row, *row.winfo_children()):
                w.bind("<Button-1>", lambda e, s=s: self.choose(s))
                w.bind("<Double-Button-1>", lambda e, s=s: (self.choose(s), self.update_it()))
            self.rows[s] = (row, bg)
        self.say = tk.Label(self, text="Choose a form, then press Update. The other forms are not touched.", bg=BAR, fg=FG, font=(FONT, 9), anchor="w", padx=10, pady=5)
        self.say.pack(side="bottom", fill="x")
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.update_it())
        self.geometry("+%d+%d" % (app.root.winfo_rootx() + 60, app.root.winfo_rooty() + 40))

    def choose(self, s):
        self.sec = s
        for k, (row, bg) in self.rows.items():
            for w in (row, *row.winfo_children()):
                w.configure(bg="#1f6f78" if k == s else bg)

    def other(self):
        self.destroy()
        self.app.one_from(True)

    def update_it(self):
        if not self.sec:
            return self.say.configure(text="Choose a form first.", fg="#ff9a8a")
        self.destroy()
        self.app.one_go(self.path, self.sec)


class Sections:
    """The table of the form's sections: a tick for those to fill in, and one for those to hide. Ticking one takes the other off.
    The third is for sections with extra sheets: those with nothing on them are hidden."""
    ROW, A, B, S, W = 21, 254, 300, 352, 388

    def __init__(self, parent, changed):
        self.changed, self.have, self.off, self.hide, self.spare = changed, set(), set(), set(), set()
        self.f = tk.Frame(parent, bg=TILE)
        self.top = tk.Canvas(self.f, width=self.W, height=38, bg=BAR, highlightthickness=0)
        self.top.pack(fill="x")
        body = tk.Frame(self.f, bg=TILE)
        body.pack(fill="both", expand=True)
        self.c = tk.Canvas(body, width=self.W, height=280, bg=TILE, highlightthickness=0, scrollregion=(0, 0, self.W, self.ROW * len(forms.SECTIONS) + 6))
        bar = tk.Scrollbar(body, command=self.c.yview)
        self.c.configure(yscrollcommand=bar.set, yscrollincrement=self.ROW)
        bar.pack(side="right", fill="y")
        self.c.pack(side="left", fill="both", expand=True)
        for c in (self.top, self.c):
            c.bind("<Button-4>", lambda e: self.c.yview_scroll(-2, "units"))
            c.bind("<Button-5>", lambda e: self.c.yview_scroll(2, "units"))
            c.bind("<MouseWheel>", lambda e: self.c.yview_scroll(-2 if e.delta > 0 else 2, "units"))
        self.c.bind("<Button-1>", self.click)
        self.top.bind("<Button-1>", self.every)
        Tip(self.top, "Hide spare: once the forms are filled in, hide the continuation sheets of a section that have nothing on them, such as Form V(b).")
        self.draw()

    def show(self, have, off, hide, spare):
        """have: the sections there is something for."""
        self.have = have
        self.hide = {s for s in hide if s not in have or s in off}      # one there is now something for shows, unless that was turned down
        self.off = set(off) | self.hide
        self.spare = set(spare) & set(forms.MORE)
        self.draw()

    def filled(self): return self.have - self.off

    def box(self, c, x, y, on, tag, col="#3cbe50"):
        c.create_rectangle(x - 7, y - 7, x + 7, y + 7, fill=col if on else BG, outline="#8b929c", tags=tag)
        if on:
            c.create_line(x - 4, y, x - 1, y + 4, x + 5, y - 4, fill="#ffffff", width=2, tags=tag)

    def draw(self):
        c, t = self.c, self.top
        c.delete("all")
        t.delete("all")
        rest = set(forms.SECTIONS) - self.filled()
        t.create_text(8, 11, anchor="w", text="Section", fill=FG, font=(FONT, 9, "bold"))
        t.create_text(8, 28, anchor="w", text="Tick up here for all, or all the rest", fill=DIM, font=(FONT, 8))
        for x, w in ((self.A, "Fill in"), (self.B, "Hide"), (self.S, "Hide spare")):
            t.create_text(x, 9, text=w, fill=FG, font=(FONT, 9, "bold"))
        self.box(t, self.A, 27, bool(self.have) and self.have == self.filled(), "fill")
        self.box(t, self.B, 27, bool(self.hide) and self.hide == rest, "hide", "#d07a1e")
        self.box(t, self.S, 27, self.spare == set(forms.MORE), "spare", "#d07a1e")
        for i, (s, name) in enumerate(forms.SECTIONS.items()):
            y = 3 + self.ROW * i + self.ROW // 2
            if i % 2:
                c.create_rectangle(0, y - self.ROW // 2, 2000, y + self.ROW // 2 + 1, fill="#333943", outline="")
            c.create_text(8, y, anchor="w", text=s, fill=DIM if s in self.hide else FG, font=(FONT, 9))
            c.create_text(92, y, anchor="w", text=name, fill=DIM if s in self.hide or s not in self.have else FG, font=(FONT, 9))
            if s in self.have:
                self.box(c, self.A, y, s not in self.off, "fill:" + s)
            else:
                c.create_text(self.A, y, text="-", fill=DIM, font=(FONT, 9), tags="none")
            self.box(c, self.B, y, s in self.hide, "hide:" + s, "#d07a1e")
            if s in forms.MORE and s not in self.hide:              # a hidden section takes all its sheets with it
                self.box(c, self.S, y, s in self.spare, "spare:" + s, "#d07a1e")

    def click(self, e):
        i = int((self.c.canvasy(e.y) - 3) // self.ROW)
        if not 0 <= i < len(forms.SECTIONS):
            return
        s = list(forms.SECTIONS)[i]
        if abs(e.x - self.B) < 24:
            if s in self.hide:
                self.hide.discard(s)
                self.off.discard(s)
            else:
                self.hide.add(s)
                self.off.add(s)
        elif abs(e.x - self.A) < 25 and s in self.have:
            if s in self.off:
                self.off.discard(s)
                self.hide.discard(s)
            else:
                self.off.add(s)
        elif abs(e.x - self.S) < 26 and s in forms.MORE and s not in self.hide:
            self.spare ^= {s}
        else:
            return
        self.draw()
        self.changed()

    def every(self, e):
        rest = set(forms.SECTIONS) - self.filled()
        if abs(e.x - self.B) < 24:
            self.hide = set() if self.hide == rest else rest
            self.off = (self.off & self.have) | self.hide
        elif abs(e.x - self.A) < 25 and self.have:
            if self.have == self.filled():
                self.off |= self.have
            else:
                self.off -= self.have
                self.hide -= self.have
        elif abs(e.x - self.S) < 26:
            self.spare = set() if self.spare == set(forms.MORE) else set(forms.MORE)
        else:
            return
        self.draw()
        self.changed()


class App:
    def __init__(self, root, drawing):
        self.root, self.dr, self.jobs, self.back = root, drawing, queue.Queue(), queue.Queue()
        self.areas, self.picking, self.give_up = {}, False, False
        self.set, self.jid, self.sp, self.saved, self.working = settings(), None, None, "", False
        root.title("Controller Forms")
        root.configure(bg=BG)
        for n in ("forms", "fill", "one", "again", "open", "area", "auto", "stop", "usual", "new", "delete", "sort"):
            Tile.icons["cf-" + n] = tk.PhotoImage(master=root, file=os.path.join(HERE, "Icons", n + ".png"))
        top = tk.Frame(root, bg=BAR)
        top.pack(fill="x")
        Tile(top, "cf-forms", "Forms", "Show where your blank ITS1827E forms are", self.choose).pack(side="left", padx=(8, 4), pady=6)
        Tile(top, "cf-again", "Read again", "Read the drawing and the traffic model again", self.read, w=72).pack(side="left", padx=4, pady=6)
        Tile(top, "cf-fill", "Fill in", "Fill in a copy of the forms and save it", self.go).pack(side="left", padx=4, pady=6)
        Tile(top, "cf-one", "Update one", "Fill in one form again in a workbook you filled in before, and leave the rest of it alone", self.one, w=78).pack(side="left", padx=4, pady=6)
        self.values = Tile(top, "cf-usual", "Usual values", "What the council asks for on every set of forms, the timetable, and the start-up stages", self.turn, w=82)
        self.values.pack(side="left", padx=4, pady=6)
        self.area = Tile(top, "cf-area", "Layout area", "Site layout, Form IV: draw a box in CADCraft round the part of the drawing to show", self.draw_area, w=78)
        self.area.pack(side="left", padx=4, pady=6)
        self.auto = Tile(top, "cf-auto", "Automatic", "Site layout, Form IV: forget the box you drew, and show all the signals and loops", self.auto_area, w=72)
        self.opener = Tile(top, "cf-open", "Open", "Open the filled-in forms", lambda: self.saved and show_file(self.saved))
        self.where = tk.Label(top, bg=BAR, fg=DIM, font=(FONT, 9), anchor="w", justify="left", wraplength=230)
        self.where.pack(side="left", fill="x", expand=True, padx=8)
        self.js = tk.Frame(root, bg=BG)
        self.js.pack(fill="x", padx=10)
        g = self.top = tk.Frame(root, bg=BG)
        g.pack(fill="x", padx=10, pady=(8, 4))
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("F.TCombobox", fieldbackground=TILE, background=TILE, foreground=FG, arrowcolor=FG, bordercolor=HOVER, lightcolor=TILE, darkcolor=TILE)
        style.map("F.TCombobox", fieldbackground=[("readonly", TILE)], foreground=[("readonly", FG)], selectbackground=[("readonly", TILE)], selectforeground=[("readonly", FG)])
        self.v = {}
        for i, (k, name) in enumerate(forms.DETAILS):
            self.v[k] = tk.StringVar(root)
            r, c = divmod(i, 2)
            tk.Label(g, text=name, bg=BG, fg=DIM, font=(FONT, 9), anchor="w").grid(row=r, column=2 * c, sticky="w", padx=(0 if c == 0 else 14, 6), pady=2)
            if k in forms.CHOICES:
                e = ttk.Combobox(g, textvariable=self.v[k], values=forms.CHOICES[k], state="readonly", style="F.TCombobox", font=(FONT, 9))
            else:
                e = tk.Entry(g, textvariable=self.v[k], bg=TILE, fg=FG, insertbackground=FG, relief="flat", font=(FONT, 9), highlightthickness=1,
                             highlightbackground=HOVER, highlightcolor="#4fd1d9")
            e.grid(row=r, column=2 * c + 1, sticky="ew", pady=2, ipady=2)
            if k in TIPS:
                Tip(e, TIPS[k])
        g.columnconfigure((1, 3), weight=1)
        self.say = tk.Label(root, bg=BAR, fg=FG, font=(FONT, 9), anchor="w", justify="left", padx=10, pady=5, wraplength=860)
        self.say.pack(side="bottom", fill="x")
        box = self.bottom = tk.Frame(root, bg=BG)
        box.pack(fill="both", expand=True, padx=10, pady=(4, 8))
        self.table = Sections(box, self.keep_details)
        self.table.f.pack(side="left", fill="y", padx=(0, 8))
        self.list = tk.Text(box, bg=TILE, fg=FG, font=(FONT, 9), relief="flat", wrap="word", height=19, width=62, padx=8, pady=6, state="disabled")
        bar = tk.Scrollbar(box, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.list.pack(side="left", fill="both", expand=True)
        self.list.tag_configure("h", foreground="#4fd1d9", font=(FONT, 10, "bold"), spacing1=8)
        self.list.tag_configure("i", lmargin1=10, lmargin2=22)
        self.list.tag_configure("d", foreground=DIM)
        self.page = usual_page.Page(root, lambda: self.set.get("usual", {}), self.keep_usual, self.message)
        threading.Thread(target=self.work, daemon=True).start()
        root.after(60, self.look)
        self.show_where()
        self.read()
        if not self.blank():
            root.after(300, lambda: self.choose(True))    # it asks once where the forms are, then remembers

    # -- work in the background
    def work(self):
        while True:
            fn, done = self.jobs.get()
            try:
                self.back.put((done, fn(), None))
            except Exception as e:
                if not isinstance(e, (RuntimeError, OSError, ValueError)):
                    traceback.print_exc()
                self.back.put((None, None, str(e) or type(e).__name__))

    def look(self):
        while not self.back.empty():
            done, got, wrong = self.back.get()
            self.working = False
            if self.area.name == "Stop":
                self.area.name = "Layout area"
                self.area.show(on=bool(self.sp and self.sp.get("picked")), icon="cf-area")
            self.message(wrong, True) if wrong else done(got)
        self.root.after(60, self.look)

    def job(self, fn, done, label):
        if self.working:
            return
        self.working = True
        self.message(label)
        self.jobs.put((fn, done))

    def message(self, s, bad=False): self.say.configure(text=s, fg="#ff9a8a" if bad else FG)

    # -- the usual values
    def turn(self):
        """Show the usual values in place of the details, or the details again."""
        if not self.sp:
            return self.message("Read a drawing first.", True)
        if self.page.winfo_manager():
            bad = usual.wrong(self.page.typed()) if self.page.chosen() else ""
            if bad:
                return self.message(bad, True)
            self.keep_details()
            self.page.pack_forget()
            self.top.pack(fill="x", padx=10, pady=(8, 4))
            self.bottom.pack(fill="both", expand=True, padx=10, pady=(4, 8))
            self.ticks()
            self.message("Check the details, then press Fill in.")
        else:
            self.top.pack_forget()
            self.bottom.pack_forget()
            self.page.pack(fill="both", expand=True, padx=10, pady=(0, 8))
            self.message("What you set here goes on the forms when you press Fill in. Press Usual values again to go back.")
        self.values.show(on=bool(self.page.winfo_manager()))

    def keep_usual(self, sets, name, was=None):
        """Remember the sets, and the one for this junction. was: the name it had before, so that other junctions keep it."""
        self.set["usual"], self.council = sets, name
        if was:
            for d in (*self.set.get("sites", {}).values(), self.set.get("mine", {})):
                if d.get("council") == was:
                    d["council"] = name
        keep(self.set)

    # -- the blank forms
    def blank(self):
        p = self.set.get("forms", "")
        return p if p and os.path.isfile(p) else ""

    def show_where(self):
        p = self.blank()
        self.where.configure(text="Blank forms: " + os.path.basename(p) if p else "Press Forms and choose your blank ITS1827E workbook.", fg=DIM if p else "#ffd27a")

    def choose(self, first=False, then=None):
        p = filebox.open_file(self.root, "Where are your blank ITS1827E forms?", filebox.EXCEL, os.path.dirname(self.set.get("forms", "")))
        if not p:
            return
        try:
            wrong = forms.known(book.Book(p))
        except Exception:
            wrong = "That file could not be read as an Excel workbook (.xlsx)."
        if wrong:
            self.message(wrong, True)
            return
        self.set["forms"] = p
        keep(self.set)
        self.show_where()
        if self.sp:
            self.ticks()
        if not self.working:
            self.message("The blank forms are found, and will be remembered.")

    # -- the drawing
    def read(self):
        self.keep_details()
        self.job(self.dr.read, lambda _: self.arrived(), "Reading the drawing...")

    def arrived(self):
        js = self.dr.jids
        for w in self.js.winfo_children():
            w.destroy()
        self.jid = self.jid if self.jid in js else js[0] if js else None
        self.tiles = {}
        if len(js) > 1:
            tk.Label(self.js, text="Junction", bg=BG, fg=DIM, font=(FONT, 9)).pack(side="left", padx=(0, 6), pady=(8, 0))
            for j in js:
                i = self.dr.m.get(j)
                b = tk.Button(self.js, text="J%d %s" % (i["no"], i["name"]), command=lambda j=j: self.pick(j), relief="flat", font=(FONT, 9), fg=FG,
                              activebackground=HOVER, activeforeground=FG, highlightthickness=0, padx=8)
                b.pack(side="left", padx=2, pady=(8, 0))
                self.tiles[j] = b
        self.use()

    def pick(self, j):
        if not self.working:
            self.keep_details()
            self.jid = j
            self.use()

    def key(self): return "%s|%s" % (self.dr.path or self.dr.title, self.jid or "")

    def use(self):
        for j, b in self.tiles.items():
            b.configure(bg="#1f6f78" if j == self.jid else TILE)
        try:
            self.sp = self.dr.spec(self.jid)
        except Exception:
            traceback.print_exc()
            self.message("The drawing could not be worked out. Try Drawing Check in Mini Signals.", True)
            return
        old = self.set.get("sites", {}).get(self.key(), {})
        self.use_area()
        site, usual = self.sp["site"], {"supply": "Extra Low Voltage-ELV", "dim": "Dimming", "work": "New", "issue": "1", "spec": "1", "limit": "5"}
        for k, v in self.v.items():
            v.set(old.get(k) or site.get(k) or (self.set.get("mine", {}).get(k) if k in MINE else "") or usual.get(k, ""))
        if old.get("limit") == "":                             # emptied on purpose, to leave Form IX blank
            self.v["limit"].set("")
        self.council = old["council"] if "council" in old else "" if old else self.set.get("mine", {}).get("council", "")    # a site from before there were any starts with none
        streams = {}
        for s in self.sp["stages"]:
            streams.setdefault(str(s["stream"]), []).append((str(s["no"]), "all red" if s["red"] else ", ".join(s["phases"]) or "no phases"))
        self.page.use(self.council, old.get("start"), old.get("revert"), streams)
        self.council = self.council if self.page.name == self.council else ""
        self.shown = self.key()
        self.ticks()
        self.found()
        self.message("Check the details, then press Fill in.")

    # -- the part of the drawing for the site layout
    def use_area(self):
        """Show the box drawn for this junction, if there is one, in place of the area worked out."""
        a = self.areas.get(self.key()) or (self.set.get("sites", {}).get(self.key(), {}).get("area") if self.dr.path else None)
        if a:
            self.sp["area"], self.sp["picked"] = tuple(a), True
        self.area.show(on=bool(a))
        if a:
            self.auto.pack(side="left", padx=4, pady=6, after=self.area)
        else:
            self.auto.pack_forget()

    def draw_area(self):
        if self.picking:
            self.give_up = True                               # pressed again: the worker stops the pick
            return
        if self.working:
            return
        if not self.sp:
            return self.message("Read a drawing first.", True)
        self.keep_details()
        self.picking, self.give_up = True, False
        self.area.name = "Stop"
        self.area.show(on=True, icon="cf-stop")
        def work():
            try:
                self.same_drawing()
                a = self.dr.pick_area(lambda: self.give_up)
                a and self.same_drawing()
                return a
            finally:
                self.picking = False
        self.job(work, self.area_drawn, "In CADCraft, click the top left corner of the area, then move down and right until the box covers it, and click again. Then press Enter to use the box. Type U to undo. Press Esc there, or Stop here, to give up.")

    def area_drawn(self, a):
        if not a:
            return self.message("No box was drawn, so the site layout is as it was.")
        self.areas[self.key()] = a
        old = self.set.setdefault("sites", {}).setdefault(self.key(), {})
        if self.dr.path:                                      # a drawing never saved has no name to remember it by
            old["area"] = [round(v, 4) for v in a]
        for k in ("off", "hide"):                             # the form is wanted after all
            old[k] = [s for s in old.get(k, ()) if s != "Form IV"]
        keep(self.set)
        self.use()
        self.root.lift()
        self.message("The site layout will show the box you drew, %s. Press Fill in, or Update one and Form IV." % self.size(a))

    def auto_area(self):
        if self.working or not self.sp:
            return
        self.keep_details()
        self.areas.pop(self.key(), None)
        self.set.get("sites", {}).get(self.key(), {}).pop("area", None)
        keep(self.set)
        self.use()
        self.message("The site layout will show all the signals and loops.")

    def size(self, a):
        s = self.dr.m.S
        return "%.0f m x %.0f m" % ((a[2] - a[0]) / s, (a[3] - a[1]) / s)

    def ticks(self):
        """Tick the sections that this drawing has something for, less those turned down before for this site."""
        old, have = self.set.get("sites", {}).get(self.key(), {}), set()
        if self.blank():
            try:
                have = forms.fillable(book.Book(self.blank()), self.sp, self.details())
            except Exception:
                traceback.print_exc()
        mine = self.set.get("mine", {})
        hide = old["hide"] if "hide" in old else [s for s in mine.get("hide", ()) if s not in have]   # a new site starts with the last one's, but hides nothing it has
        self.table.show(have, old.get("off", ()), hide, old.get("spare", mine.get("spare", ())))

    def keep_details(self):
        if not getattr(self, "shown", None):
            return
        d = {k: v.get().strip() for k, v in self.v.items()}
        if not (self.page.chosen() and usual.wrong(self.page.typed())):        # what cannot be used is not kept
            self.page.keep()
        d.update(council=self.council, start={k: v for k, v in self.page.start.items() if v}, revert={k: v for k, v in self.page.revert.items() if v})
        d.update({k: v for k, v in self.set.get("sites", {}).get(self.shown, {}).items() if k in ("off", "hide", "spare", "book", "area")})
        if self.table.have:                                   # not before the blank forms are found
            d["off"], d["hide"] = sorted(self.table.off & self.table.have), sorted(self.table.hide)
            d["spare"] = sorted(self.table.spare)
        self.set.setdefault("sites", {})[self.shown] = d
        self.set["mine"] = {**self.set.get("mine", {}), **{k: d[k] for k in (*MINE, "hide", "spare") if k in d}}
        keep(self.set)

    def write(self, groups):
        self.list.configure(state="normal")
        self.list.delete("1.0", "end")
        for title, rows in groups:
            if rows:
                self.list.insert("end", title + "\n", "h")
                for r in rows:
                    a, b = r if isinstance(r, tuple) else (r, "")
                    self.list.insert("end", a, "i")
                    self.list.insert("end", ("  " + b if b else "") + "\n", ("i", "d"))
        self.list.configure(state="disabled")

    def found(self):
        s = self.sp
        src = "traffic model" if s["model"] else "drawing"
        def many(n, one, more=None): return "%d %s" % (n, one if n == 1 else more or one + "s")
        ph = s["phases"]
        rows = [(many(len(ph), "phase") + (": " + ", ".join(ph) if ph else ""), src),
                (many(len(s["ig"]), "intergreen"), src), (many(len(s["stages"]), "stage", "stages") + ", with all red", src if s["stages"] else ""),
                (many(len(s["delays"]), "phase delay"), src), (many(len(s["plans"]), "timing plan"), "" if s["plans"] else "these come from the traffic model"),
                (many(len(s["detectors"]), "detector") + " of " + many(len(s["kinds"]), "type"), "drawing")]
        if s.get("area"):
            a, b = frame(s["area"])
            rows.append(("site layout, " + self.size((*a, *b)), "the box you drew" if s.get("picked") else "round the signals and loops"))
        self.write([("Found", [r if not r[0].startswith("0 ") else (r[0], "") for r in rows]), ("Look at these", ["%s: %s" % c for c in s["check"]])])

    # -- filling in
    def go(self):
        if self.working:
            return
        if not self.sp:
            return self.message("Read a drawing first.", True)
        if not self.sensible():
            return
        if not self.blank():
            self.choose()
            if not self.blank():
                return
        if len(self.table.hide) == len(forms.SECTIONS):
            return self.message("Every section is ticked to be hidden. Leave at least one to show.", True)
        self.keep_details()
        d = self.details()
        name = re.sub(r'[\\/:*?"<>|]+', "-", " ".join(x for x in (d["site"], d["name"]) if x)).strip(" .-") or "Site"
        path = filebox.save_file(self.root, "Save the filled-in forms", filebox.EXCEL, name + " - Controller Specification", os.path.dirname(self.dr.path))
        if path:
            sp, jid, blank, off, hide, spare = copy.deepcopy(self.sp), self.jid, self.blank(), set(self.table.off), set(self.table.hide), set(self.table.spare)
            def work():
                self.same_drawing()
                return make(self.dr, sp, d, blank, path, off, hide, spare, jid)
            self.job(work, lambda r: self.filled(r, path), "Filling in the forms...")

    def done_with(self, path):
        """Remember the workbook for this junction, and offer to open it."""
        self.saved = path
        self.set.setdefault("sites", {}).setdefault(self.shown, {})["book"] = path
        keep(self.set)
        self.opener.pack(side="left", padx=4, pady=6, after=self.auto if self.auto.winfo_manager() else self.area)

    # -- filling in one form again
    def one(self):
        """Read the drawing as it is now, then ask which form."""
        if self.working or not self.sensible():
            return
        if not self.blank():
            self.choose()
            if not self.blank():
                return
        self.keep_details()
        self.job(self.dr.read, lambda _: (self.arrived(), self.one_from()), "Reading the drawing...")

    def one_from(self, ask=False):
        path = self.set.get("sites", {}).get(self.shown, {}).get("book", "")
        if ask or not os.path.isfile(path):
            path = filebox.open_file(self.root, "Which filled-in workbook?", filebox.EXCEL, os.path.dirname(path or self.dr.path))
        if path:
            sp, d, blank = copy.deepcopy(self.sp), self.details(), self.blank()
            self.job(lambda: compare(sp, d, blank, path), lambda r: (self.message("Choose the form to update."), One(self, path, *r)), "Comparing the workbook with the drawing...")

    def one_go(self, path, sec):
        sp, d, blank, jid = copy.deepcopy(self.sp), self.details(), self.blank(), self.jid
        def work():
            self.same_drawing()
            return make_one(self.dr, sp, d, blank, path, sec, jid)
        self.job(work, lambda r: self.one_done(r, path, sec), "Updating %s..." % sec)

    def one_done(self, r, path, sec):
        self.done_with(path)
        g = [(t, [tuple(x.split(": ", 1)) if t == "Still to fill in" else x for x in l]) for t, l in update.groups(r)]
        if not r["changed"] and not r["pictures"]:
            self.write(g)
            return self.message("%s was up to date already, so nothing was saved." % sec)
        self.write([("Updated " + sec, [forms.SECTIONS[sec]])] + g)
        self.message("Updated %s in %s. The one before is beside it, ending in \"previous\"." % (sec, os.path.basename(path)))

    def details(self):
        return {**{k: v.get().strip() for k, v in self.v.items()}, "council": self.council, "usual": self.page.chosen(),
                "start": dict(self.page.start), "revert": dict(self.page.revert)}

    def sensible(self):
        """Whether the details can be used; says so if not."""
        s = self.v["limit"].get().strip()
        if s and not (s.isascii() and s.isdigit() and int(s) <= 99):
            self.message("Type the minimum intergreen as a whole number of seconds, such as 5.", True)
            return False
        bad = usual.wrong(self.page.typed()) if self.page.chosen() else ""
        if bad:
            if not self.page.winfo_manager():
                self.turn()
            self.message(bad, True)
            return False
        if self.page.winfo_manager():                         # the lists of what was done are on the other page
            self.turn()
        return True

    def same_drawing(self):
        st = self.dr.c.state()
        if not st["doc"] or (st["doc"][1] or "", st["title"]) != (self.dr.path, self.dr.title):
            raise RuntimeError("Another drawing is open in CADCraft now. Press Read again first.")

    def filled(self, r, path):
        self.done_with(path)
        left = {}
        for f, w in r["left"]:
            left.setdefault(f, []).append(w)
        self.write([("Filled in", [(f + ": " + ", ".join(dict.fromkeys(w for w, _ in l)), "from " + " and ".join(dict.fromkeys(s for _, s in l))) for f, l in r["done"].items()]),
                    ("Hidden in the workbook", ([", ".join(r["hidden"])] if r["hidden"] else []) + ["%s spare sheets: %s" % x for x in forms.spares(r["spare"])]),
                    ("Usual values used: check these", r["usual"]), ("Look at these", ["%s: %s" % c for c in r["check"]]),
                    ("Still to fill in", [f + ": " + "; ".join(l) for f, l in left.items()])])
        self.message("Saved %s, with this list beside it." % os.path.basename(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--connect", default="127.0.0.1:7979")
    ap.add_argument("--cli", default="")
    ap.add_argument("--from-ribbon", action="store_true", help="started by Mini Signals, which sends a line to bring the window to the front")
    ap.add_argument("--beside", default="", help="X,Y: where to open, or as near as the screen allows")
    a = ap.parse_args()
    root = tk.Tk(className="ControllerForms")
    keys.number_pad(root)
    app = App(root, Drawing(cad.Cad(a.cli or cad.find_cli(), a.connect)))
    root.update_idletasks()
    if a.beside:
        x, y = (int(v) for v in a.beside.split(","))
        root.geometry("+%d+%d" % (max(0, min(x, root.winfo_screenwidth() - root.winfo_reqwidth() - 20)),
                                  max(0, min(y, root.winfo_screenheight() - root.winfo_reqheight() - 80))))
    def leave():
        app.keep_details()
        app.give_up, end = True, time.time() + 3
        while app.picking and time.time() < end:          # CADCraft is not left asking for a corner
            time.sleep(0.05)
        app.dr.c.close()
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
