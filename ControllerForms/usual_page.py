"""The Usual values page of the Controller Forms window: what a council asks for, and what is chosen for this junction."""
import copy
import tkinter as tk
from tkinter import ttk

import usual as U
from TrafficModel import BAR, BG, DIM, FG, FONT, HOVER, TILE, Tile, Tip

NONE = "None"


class Page(tk.Frame):
    """get(): the designer's own sets; put(sets, name): keep them and the one chosen; say(text, bad)."""
    def __init__(self, parent, get, put, say):
        super().__init__(parent, bg=BG)
        self.get, self.put, self.say, self.name, self.sure, self.filling = get, put, say, NONE, False, False
        self.start, self.revert, self.streams, self.rows = {}, {}, {}, []
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", pady=(8, 2))
        self.label(top, "Council").pack(side="left", padx=(0, 6))
        self.pick = tk.StringVar(self)
        self.list = self.combo(top, self.pick, (), 36)
        self.list.pack(side="left", ipady=2)
        self.list.bind("<<ComboboxSelected>>", lambda e: self.choose(self.pick.get()))
        Tile(top, "cf-new", "New", "Start a set for a council, from a copy of this one", self.new, w=56, h=52).pack(side="left", padx=(10, 2))
        self.bin = Tile(top, "cf-delete", "Delete", "Delete this set", self.delete, w=56, h=52)
        self.bin.pack(side="left", padx=2)
        self.title = tk.StringVar(self)
        self.named = self.label(top, "Name")
        self.entry = self.box(top, self.title, 30)
        for e in ("<Return>", "<FocusOut>"):
            self.entry.bind(e, lambda _: self.rename())
        self.about = tk.Label(self, bg=BG, fg=DIM, font=(FONT, 9), anchor="w", justify="left", wraplength=840)
        self.about.pack(fill="x", pady=(0, 4))
        self.v, self.d, self.inputs = {}, {}, []
        mid = tk.Frame(self, bg=BG)
        mid.pack(fill="x")
        a = self.part(mid, "Limits")
        a.pack(side="left", anchor="n", padx=(0, 18))
        for i, (k, name) in enumerate(U.LIMITS):
            self.v[k] = tk.StringVar(self)
            self.label(a, name).grid(row=i + 1, column=0, sticky="w", pady=1)
            e = self.combo(a, self.v[k], ("", U.LONGEST), 15, "normal") if k == "first" else self.box(a, self.v[k], 7)
            e.grid(row=i + 1, column=1, sticky="w", padx=(8, 0), pady=1, ipady=1)
            self.inputs.append(e)
            if k in U.TIPS:
                Tip(e, U.TIPS[k])
        b = self.part(mid, "Stages of this junction")
        b.pack(side="left", anchor="n")
        self.stages = tk.Frame(b, bg=BG)
        self.stages.grid(row=1, column=0, sticky="w")
        g = self.part(self, "Detectors")
        g.pack(fill="x", pady=(8, 0))
        for c, (key, name) in enumerate(U.COLUMNS):
            self.label(g, name).grid(row=1, column=c + 1, sticky="w", padx=(0, 6))
        for r, (k, name) in enumerate(U.KINDS):
            self.label(g, name, FG).grid(row=r + 2, column=0, sticky="w", padx=(0, 10))
            for c, (key, _) in enumerate(U.COLUMNS):
                if (k, key) in U.NOT_FOR:
                    continue
                v = self.d[k, key] = tk.StringVar(self)
                e = self.combo(g, v, ("", *U.MODES.values()), 20) if key == "mode" else self.box(g, v, 24 if key == "make" else 9)
                e.grid(row=r + 2, column=c + 1, sticky="w", padx=(0, 6), pady=1, ipady=1)
                self.inputs.append(e)
        t = self.part(self, "Timetable, Form XIV")
        t.pack(fill="both", expand=True, pady=(8, 4))
        bar = tk.Frame(t, bg=BG)
        bar.grid(row=1, column=0, sticky="n", padx=(0, 8))
        Tile(bar, "cf-new", "Add line", "Add a line to the timetable", self.add_time, w=64, h=52).pack(pady=(0, 4))
        Tile(bar, "cf-sort", "In order", "Put the lines in order, by day and then by time", self.sort, w=64, h=52).pack()
        t.columnconfigure(1, weight=1)
        t.rowconfigure(1, weight=1)
        g = tk.Frame(t, bg=TILE)
        g.grid(row=1, column=1, sticky="nsew")
        head = tk.Frame(g, bg=BAR)
        head.pack(fill="x")
        for c, (w, name) in enumerate(self.TABLE):
            head.columnconfigure(c, minsize=w)
            tk.Label(head, text=name, bg=BAR, fg=FG, font=(FONT, 9), anchor="w").grid(row=0, column=c, sticky="w", padx=(4, 0), pady=3)
        self.sheet = tk.Canvas(g, bg=TILE, highlightthickness=0, height=self.ROW * 5, width=sum(w for w, _ in self.TABLE), yscrollincrement=self.ROW)
        scroll = tk.Scrollbar(g, command=self.sheet.yview)
        self.sheet.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.sheet.pack(side="left", fill="both", expand=True)
        self.times = tk.Frame(self.sheet, bg=TILE)
        self.sheet.create_window(0, 0, anchor="nw", window=self.times)
        self.wheel(self.sheet)

    ROW, TABLE = 26, ((30, "No."), (140, "Days"), (74, "Time"), (196, "Function"), (104, "Plan / parameter"), (184, "Wording on the form"), (28, ""))

    # -- the parts of the page
    def label(self, parent, text, fg=DIM): return tk.Label(parent, text=text, bg=BG, fg=fg, font=(FONT, 9), anchor="w")

    def part(self, parent, title):
        f = tk.Frame(parent, bg=BG)
        tk.Label(f, text=title, bg=BG, fg="#4fd1d9", font=(FONT, 10, "bold"), anchor="w").grid(row=0, column=0, columnspan=9, sticky="w")
        return f

    def box(self, parent, v, w):
        return tk.Entry(parent, textvariable=v, width=w, bg=TILE, fg=FG, insertbackground=FG, relief="flat", font=(FONT, 9), highlightthickness=1,
                        highlightbackground=HOVER, highlightcolor="#4fd1d9", disabledbackground=BG, disabledforeground=DIM)

    def combo(self, parent, v, values, w, state="readonly"):
        e = ttk.Combobox(parent, textvariable=v, values=values, width=w, state=state, style="F.TCombobox", font=(FONT, 9))
        e.kind = state
        for b in ("<MouseWheel>", "<Button-4>", "<Button-5>"):    # the wheel does not change a value by accident
            e.bind(b, lambda _: "break")
        return e

    # -- the sets
    def use(self, name, start, revert, streams):
        """Show a set, and this junction's choices. streams: {number: [(stage, what it is)]}"""
        self.start, self.revert, self.streams = dict(start or {}), dict(revert or {}), streams
        self.show(name)
        for w in self.stages.winfo_children():
            w.destroy()
        if not streams:
            self.label(self.stages, "The stages of this junction are not known.").grid(row=0, column=0)
            return
        for c, t in ((1, "Start-up stage"), (2, "Reversion stage")):
            self.label(self.stages, t).grid(row=0, column=c, sticky="w", padx=(0, 6))
        for r, (n, l) in enumerate(streams.items()):
            self.label(self.stages, "Stream %s" % n, FG).grid(row=r + 1, column=0, sticky="w", padx=(0, 8))
            for c, d in ((1, self.start), (2, self.revert)):
                v, words = tk.StringVar(self), {no: "%s: %s" % (no, t) for no, t in l}
                v.set(words.get(d.get(n), ""))
                e = self.combo(self.stages, v, ("", *words.values()), 22)
                e.v = v
                e.bind("<<ComboboxSelected>>", lambda _, d=d, n=n, v=v: d.update({n: v.get().split(":")[0]}))
                e.grid(row=r + 1, column=c, sticky="w", padx=(0, 6), pady=1)

    def show(self, name):
        every = U.sets(self.get())
        self.name, self.sure = name if name in every else NONE, False
        s, on = every.get(self.name) or U.blank(), self.name != NONE
        self.list.configure(values=(NONE, *every))
        self.pick.set(self.name)
        self.filling = True
        for k, v in self.v.items():
            v.set(s[k])
        for (k, c), v in self.d.items():
            x = s["det"][k].get(c, "")
            v.set(U.MODES.get(x, "") if c == "mode" else x)
        for e in self.inputs:
            e.configure(state=getattr(e, "kind", "normal") if on else "disabled")
        self.fill_times(s["times"])
        self.filling = False
        own = on
        self.title.set(self.name if own else "")
        self.named.pack_forget()
        self.entry.pack_forget()
        if own:
            self.named.pack(side="left", padx=(12, 6))
            self.entry.pack(side="left", ipady=2)
        self.tell()

    def tell(self):
        self.about.configure(text="Press New to type in a council's usual values, or choose one you have already done. Without one, these are left for you to fill in." if self.name == NONE
                             else "Anything left empty here stays empty on the forms. The set can be used for any junction.")

    def typed(self):
        """The set as it is on the page."""
        s = U.blank()
        for k, v in self.v.items():
            s[k] = v.get().strip()
        for (k, c), v in self.d.items():
            x = v.get().strip()
            x = x[:1] if c == "mode" else x
            if x:
                s["det"][k][c] = x
        days = {n: k for k, n in U.DAYS.items()}
        fns = {f[0]: k for k, f in U.FUNCTIONS.items()}
        s["times"] = [[days.get(d.get(), ""), U.clock(t.get()), fns.get(f.get(), ""), p.get().strip(), w.get().strip()] for _, d, t, f, p, w in self.rows]
        return s

    def keep(self):
        """Save what has been typed."""
        if self.filling:
            return
        mine = copy.deepcopy(self.get() or {})
        if self.name != NONE:
            mine[self.name] = self.typed()
        self.put(mine, "" if self.name == NONE else self.name)

    def chosen(self): return self.typed() if self.name != NONE else None

    def choose(self, name):
        self.keep()
        self.show(name)
        self.keep()

    def new(self):
        self.keep()
        every, n, mine = U.sets(self.get()), 1, copy.deepcopy(self.get() or {})
        while (name := "New council" + (" %d" % n if n > 1 else "")) in every:
            n += 1
        mine[name] = self.typed()
        self.put(mine, name)
        self.show(name)
        self.entry.focus_set()
        self.entry.select_range(0, "end")
        self.say("Type the council's name, then its values.")

    def rename(self):
        name, old = self.title.get().strip(), self.name
        if old == NONE or name == old:
            return
        if not name or name == NONE or name in U.sets(self.get()):
            self.title.set(old)
            return self.say("There is already a set with that name." if name else "The set needs a name.", True)
        self.keep()
        mine = {name if k == old else k: v for k, v in self.get().items()}
        self.name = name
        self.put(mine, name, old)
        self.list.configure(values=(NONE, *U.sets(mine)))
        self.pick.set(name)

    def delete(self):
        self.keep()
        mine = copy.deepcopy(self.get() or {})
        if self.name not in mine:
            return self.say("Choose a set first.")
        if not self.sure:
            self.sure = True
            return self.say("Press Delete again to delete %s. Junctions that use it will have no set." % self.name, True)
        mine.pop(self.name)
        self.put(mine, "")
        self.show(NONE)
        self.say("Done.")

    # -- the timetable
    def wheel(self, w):
        for b, n in (("<Button-4>", -1), ("<Button-5>", 1), ("<MouseWheel>", 0)):
            w.bind(b, lambda e, n=n: (self.sheet.yview_scroll(n or (-1 if e.delta > 0 else 1), "units"), "break")[1])

    def add_time(self, x=None):
        if self.name == NONE:
            return self.say("Choose a council or press New first.", True)
        if len(self.rows) >= U.ROWS:
            return self.say("The timetable has room for %d lines." % U.ROWS, True)
        last = self.typed()["times"][-1] if x is None and self.rows else None      # the next is most often of the same kind
        day, at, fn, v, what = x or ([last[0], "", last[2], "", ""] if last else ["9", "", "1", "", ""])
        f = tk.Frame(self.times, bg=TILE, height=self.ROW)
        vs = [tk.StringVar(self, s) for s in (U.DAYS.get(day, ""), at, U.FUNCTIONS.get(fn, ("",))[0], v, what)]
        row = (f, *vs)
        f.no = tk.Label(f, bg=TILE, fg=DIM, font=(FONT, 9), anchor="w")
        days = self.combo(f, vs[0], tuple(U.DAYS.values()), 17)
        when = self.box(f, vs[1], 8)
        does = self.combo(f, vs[2], tuple(q[0] for q in U.FUNCTIONS.values()), 25)
        param = self.combo(f, vs[3], (), 11, "normal")
        words = self.box(f, vs[4], 24)
        out = tk.Button(f, text="\u2715", command=lambda: self.drop(row), bg=TILE, fg=FG, activebackground=HOVER, activeforeground=FG, relief="flat", font=(FONT, 8), padx=4, pady=0, highlightthickness=0)
        for c, (w, (size, _)) in enumerate(zip((f.no, days, when, does, param, words, out), self.TABLE)):
            f.columnconfigure(c, minsize=size)
            w.grid(row=0, column=c, sticky="w", padx=(4, 0), pady=2, ipady=0 if w in (f.no, out) else 1)
            self.wheel(w)
        self.wheel(f)
        when.bind("<FocusOut>", lambda e: vs[1].set(U.clock(vs[1].get())))
        def choices(clear=True):
            k = next((k for k, q in U.FUNCTIONS.items() if q[0] == vs[2].get()), "0")
            param.configure(values=U.FUNCTIONS[k][2], state="disabled" if k == "0" else "normal")
            if clear and (k == "0" or vs[3].get() not in U.FUNCTIONS[k][2]):
                vs[3].set("")
        does.bind("<<ComboboxSelected>>", lambda e: choices())
        choices(False)
        Tip(when, "Hours, minutes and seconds, such as 07:30:00")
        Tip(param, "Plan: choose a period, or type a plan number. Maximum greens: choose a period, or type a set from A to H. For the others, choose or type what the form should say")
        Tip(words, "What goes under Introduce Function Required, such as the phase or the sign. Leave it empty for the usual words")
        self.rows.append(row)
        self.place()
        if x is None:
            self.sheet.update_idletasks()
            self.sheet.yview_moveto(1)
            when.focus_set()

    def fill_times(self, times):
        for row in self.rows:
            row[0].destroy()
        self.rows = []
        for x in times:
            self.add_time(x)
        self.place()
        self.sheet.yview_moveto(0)

    def sort(self): self.fill_times(U.in_order(self.typed()["times"]))

    def drop(self, row):
        self.rows.remove(row)
        row[0].destroy()
        self.place()

    def place(self):
        for i, (f, *_) in enumerate(self.rows):
            f.no.configure(text=str(i + 1))
            f.place_forget()
            f.place(x=0, y=i * self.ROW, width=sum(w for w, _ in self.TABLE), height=self.ROW)
        h = len(self.rows) * self.ROW
        self.times.configure(width=sum(w for w, _ in self.TABLE), height=max(h, 1))
        self.sheet.configure(scrollregion=(0, 0, 1, max(h, self.ROW * 5)))
