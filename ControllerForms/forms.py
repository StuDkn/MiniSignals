"""Puts a specification (gather.spec) into the ITS1827E forms.

fill() returns what was filled in, by form, and what is left for the designer. It writes only cells the
form leaves unlocked. What the drawing and the model do not say is left empty; the few usual values that
are put in are named in the notes on Form III, to be checked.
"""
import copy
import datetime
import re
import textwrap

import book
import gather
import usual as U
from gather import LETTERS, PEDS

BOXES = [(r, c) for r in (4, 18) for c in ("B", "J", "R", "Z")]       # the eight stage boxes on a Form V
NOS = {"B": ("D", "G"), "J": ("L", "O"), "R": ("T", "W"), "Z": ("AB", "AE")}
SUB = ["Form V", "Form V(a)", "Form V(b)", "Form V(c)"]
STREAMS = ("R", "T", "V", "X", "Z", "AB", "AD", "AF")
DETAILS = (("customer", "Customer"), ("name", "Site name"), ("drawing", "Drawing number"), ("site", "Site reference"), ("authority", "Authority ID"),
           ("spec", "Specification issue"), ("issue", "Form issue"), ("initials", "Originator's initials"), ("engineer", "Customer's engineer"),
           ("phone", "Telephone"), ("email", "E-mail"), ("make", "Controller make and type"), ("comms", "Communications"),
           ("supply", "Operating voltage"), ("dim", "Lamp dimming"), ("work", "New or modification"),
           ("limit", "Minimum intergreen (s)"))
CHOICES = {"supply": ("Extra Low Voltage-ELV", "Mains-LV", "Distributed Control System-ELV"), "dim": ("Dimming", "None"), "work": ("New", "Modification")}


LAYOUT = 1.625                                             # width to height of the space for the site layout on Form IV
SECTIONS = {"Admin": "Cover", "Form I": "General site data", "Form II": "Index", "Form III": "Notes", "Form IV": "Site layout", "Form V": "Stages",
            "Form VI": "Phases", "Form VII": "Conflicting phases", "Form VIII": "Intergreens", "Form IX": "Intergreen limits",
            "Form X": "Lamp monitoring", "Form XI": "Phase delays", "Form XII": "Use of stages", "Form XIII": "Stage moves", "Form XIV": "Time clock",
            "Form XV": "Mode priority", "Form XVI": "Fixed time mode", "Form XVII": "Phase green times", "Form XVIII": "Detection",
            "Form XIX": "All red extension", "Form XX": "Speed assessment", "Form XXI": "Cableless linking", "Form XXII": "Hurry calls",
            "Form XXIII": "UTC", "Form XXIV": "MOVA", "Form XXV": "Manual panel", "Form XXVI": "Priority and emergency",
            "Form XXVII": "Pedestrian timings", "Form XXVIII": "Standalone crossing", "Form XXIX": "Light rapid transit",
            "Form XXX": "Other inputs and outputs", "Form XXXI": "Special conditions", "Form XXXII": "Power", "Form XXXIII": "Summary sheet"}


# the sections with more sheets of the same kind to carry on to, and the first sheet that is one of those
MORE = {"Form V": "a", "Form XIII": "a", "Form XIV": "a", "Form XVIII": "b", "Form XXI": "a", "Form XXXI": "a"}


def extra(form):
    """Whether a sheet is only there to carry on from the one before it."""
    m = re.search(r"\((\w)\)$", form)
    return bool(m) and section(form) in MORE and m[1] >= MORE[section(form)]


def section(form):
    """The section a sheet belongs to: Form XVIII(a) is part of Form XVIII."""
    m = re.match(r"Form [IVXL]+", form)
    return m[0] if m else form


def known(b, blank=True):
    """What is wrong with a workbook as a set of these forms, or ''. blank: it is to have nothing in it yet."""
    need = ["Form I", "Form III", "Form IV", "Form V", "Form VI", "Form VII", "Form VIII", "Form XII", "Form XVII", "Form XVIII(a)", "Form XXI"]
    if any(n not in b.sheets for n in need):
        return "This workbook is not the ITS1827E controller specification: it has no %s." % next(n for n in need if n not in b.sheets)
    v, p = b.sheets["Form VI"], b.sheets["Form VIII"]
    if not (v.free("C8") and v.free("L39") and p.free("D5") and b.sheets["Form V"].free("D4") and b.sheets["Form I"].free("M6")):
        return "These forms are not laid out like ITS1827E Rev 1.04, which is the one Mini Signals can fill in."
    if blank and (v.text("C8") or b.sheets["Form I"].text("M6")):
        return "These forms already have something in them. Choose the blank ones."
    return ""


class Fill:
    def __init__(self, b, sp, details):
        self.b, self.sp, self.d, self.done, self.usual, self.left = b, sp, details, {}, [], []
        self.src = "traffic model" if sp["model"] else "drawing"
        self.u, self.who = U.whole(details.get("usual")), "usual values"                 # what the council asks for
        self.of = " (%s)" % details["council"] if details.get("council") else ""

    def put(self, form, ref, value, what="", src=None):
        if self.b.sheets[form].set(ref, value) and what:
            self.say(form, what, src)

    def say(self, form, what, src=None):
        if self.b.sheets[form].off:
            return
        l = self.done.setdefault(form, [])
        if (what, src or self.src) not in l:
            l.append((what, src or self.src))

    def todo(self, form, what): self.left.append((form, what))

    def comment(self, form, ref, s): self.b.sheets[form].set(ref, s)


def phase_col(p, first): return book.col(first + LETTERS.index(p))


def fillable(b, sp, details):
    """The sections that this drawing has something for. Nothing is saved, and the book is not to be used again."""
    return {"Form I", "Form III"} | {section(k) for k in fill(b, copy.deepcopy(sp), details, sp.get("area") and "", {s["no"]: "" for s in sp["stages"] if s.get("window")}, look=True)["done"]}          # those two take what is typed in, and the notes


def fill(b, sp, details, layout=None, windows=None, source="", off=(), hide=(), spare=(), look=False, only=None):
    """b: the open blank Book; layout: a PNG of the site; windows: {stage number: PNG} for stages drawn on the drawing.
    off: sections to leave as they came; hide: sections to hide; spare: sections whose extra sheets are
    hidden if nothing has been put on them. look: only to see what there is, so with no pictures.
    only: the one section to fill in, with every other sheet left alone (update.py)."""
    for n, s in b.sheets.items():
        s.off, s.hide = section(n) in off or only is not None and section(n) != only, section(n) in hide
    f = Fill(b, sp, details)
    d, ph, st = details, sp["phases"], sp["stages"]
    site(f, d)
    if layout or look and layout is not None:
        look or b.sheets["Form IV"].picture("B4", layout, "Site layout from the drawing")
        f.say("Form IV", "Site layout", "drawing")
    else:
        f.todo("Form IV", "Site layout")
    stages(f, st, windows or {})
    phases(f, ph)
    grid(f, ph)
    use(f, ph, st)
    timings(f, ph)
    detectors(f)
    linking(f)
    timetable(f)
    panel(f, ph, st)
    people(f, ph)
    power(f)
    def of(s):                                                 # which section a line of the notes is about
        m = re.match(r"Form [IVXL]+", s)
        return m and m[0]
    f.usual = [s for s in f.usual if of(s) not in off and of(s) not in hide]
    f.left = [q for q in f.left if section(q[0]) not in off and section(q[0]) not in hide]
    f.left += [(s, "Not ticked, so left as it came") for s in SECTIONS if s in off and s not in hide and s in b.sheets]
    notes(f, source)
    empty = [n for n, s in b.sheets.items() if section(n) in spare and extra(n) and not s.hide and not s.put and not s.shapes]
    for n in empty:
        b.sheets[n].hide = True
    footers(f)
    if only:
        f.usual, f.left, sp["notes"] = [s for s in f.usual if of(s) == only], [q for q in f.left if section(q[0]) == only], []
    f.left.sort(key=lambda q: list(b.sheets).index(q[0]))
    order = list(b.sheets)
    return {"done": {k: f.done[k] for k in order if k in f.done}, "left": f.left, "usual": f.usual + sp["notes"], "check": sp["check"],
            "hidden": [s for s in SECTIONS if s in hide], "spare": empty}


def site(f, d):
    I = "Form I"
    for k, ref in (("customer", "M4"), ("name", "M6"), ("drawing", "M8"), ("make", "M12"), ("comms", "M23"), ("engineer", "B26"), ("phone", "M26"),
                   ("email", "X26"), ("authority", "D32"), ("site", "D34"), ("spec", "M34"), ("work", "M10"), ("supply", "M29"), ("dim", "X29")):
        f.put(I, ref, d.get(k), "Site details", "details entered")
        if not d.get(k):
            f.todo(I, dict(DETAILS)[k])
    f.put(I, "AB10", "Standalone" if f.sp["alone"] else "Junction")
    if f.sp["mova"]:
        f.put(I, "M14", "MOVA control", "MOVA", "drawing")


def stages(f, st, windows):
    if not st:
        f.todo("Form V", "Stage diagrams: the drawing has no staging and there is no traffic model")
        return
    first = f.b.sheets["Form V"]
    first.clear = True                                        # its example diagrams and numbers
    for r, c in BOXES:
        for k in NOS[c]:
            first.wipe(k + str(r))
    for i, s in enumerate(st):
        form, (r, c) = SUB[i // 8], BOXES[i % 8]
        sh, (a, n) = f.b.sheets[form], NOS[c]
        sh.set(a + str(r), s["stream"])
        sh.set(n + str(r), s["no"])
        places = [(sh, c + str(r + 1))]
        if i < 12:
            places.append((f.b.sheets["Form XXXIII"], ("B", "J", "R", "Z", "AH", "AP")[i % 6] + ("5" if i < 6 else "19")))
        words = "Stage %d: %s" % (s["no"], "all red" if s["red"] else "phases " + ", ".join(s["phases"]))
        for q, ref in places:
            if s.get("prims"):
                q.diagram(ref, s["prims"] + ([{"t": "text", "at": (0.5, 0.5), "s": "All Red", "w": 60}] if s["red"] else []), words)
            elif windows.get(s["no"]):
                q.picture(ref, windows[s["no"]], words)
        f.say(form, "Stage diagrams")
        if i < 12:
            f.say("Form XXXIII", "Stage diagrams")
    for k, n in enumerate(sorted({s["stream"] for s in st})[:8]):
        first.set(STREAMS[k] + "32", n)
        red = next((s["no"] for s in st if s["stream"] == n and s["red"]), None)
        if red is not None:
            first.set(STREAMS[k] + "33", red)
    f.say("Form V", "Streams and all-red stages")
    streams = sorted({s["stream"] for s in st})[:8]
    for key, row, name in (("start", "34", "Start-up stage"), ("revert", "35", "Reversion stage")):
        ask = []
        for k, n in enumerate(streams):
            v, have = str((f.d.get(key) or {}).get(str(n)) or ""), [str(s["no"]) for s in st if s["stream"] == n]
            if v in have:
                f.put("Form V", STREAMS[k] + row, int(v), name + "s", "details entered")
                continue
            ask.append(n)
            if v:
                f.sp["check"].append(("Stages", "%s %s of stream %d is not one of its stages now, so it is left empty. Choose it again in Usual values." % (name, v, n)))
        if ask:
            f.todo("Form V", name + (" of stream " + ", ".join(map(str, ask)) if len(streams) > 1 else ""))


def phases(f, ph):
    F = "Form VI"
    if not ph:
        f.todo(F, "Phases: none were found")
        return
    ask = []
    for p, x in ph.items():
        r = str(8 + LETTERS.index(p))
        f.put(F, "C" + r, x["name"] or "Phase " + p, "Phases", "traffic model" if x["src"] == "model" else "drawing")
        f.put(F, "L" + r, x["type"], "Types of phase", "traffic model and drawing" if x["src"] == "model" and x.get("heads") else None)
        if x["type"] in PEDS or x["type"] == "T":
            f.put(F, "N" + r, 1 if x["type"] in PEDS else 0)
            f.put(F, "Q" + r, 0)
        elif x["type"]:
            ask.append(p)
        f.put(F, "S" + r, x.get("assoc"), "Associated phases")
        if x["type"] in ("PD", "TF", "CD"):
            f.put(F, "U" + r, x.get("clear"), "Pedestrian blackout")
        f.put(F, "W" + r, x.get("min"), "Minimum greens")
        if not x["name"]:
            f.todo(F, "Location of phase " + p)
    f.usual.append("Form VI: phases appear always (0), pedestrians only if demanded (1), and end with the stage (0).")
    guess = [p for p, x in ph.items() if x.get("guess")]
    if guess:
        f.usual.append("Form VI: road names of phases %s are the nearest on the drawing." % ", ".join(guess))
    if ask:
        f.todo(F, "How the arrow phase%s %s appear%s and end%s" % ("" if len(ask) == 1 else "s", ", ".join(ask), *["s" if len(ask) == 1 else ""] * 2))
    if any("min" not in x for x in ph.values()):
        f.todo(F, "Minimum greens")
    limits(f, ph)


def limits(f, ph):
    F, u, used, ask = "Form VI", f.u, {}, []
    for p, x in ph.items():
        if x["type"] in PEDS:
            size = x.get("len")
            k = "ped" if not u["ped_long"] or u["ped_long"] == u["ped"] or size is not None and size < 9 else "ped_long" if size is not None else ""
        else:
            k = {"T": "veh", "F": "arrow", "I": "arrow"}.get(x["type"], "")
        v = u[k] if k else ""
        if not v:
            ask.append(p)
            continue
        f.put(F, "Y" + str(8 + LETTERS.index(p)), int(v), "Minimum green limits", f.who)
        used.setdefault(v, []).append(p)
        if x.get("min") is not None and x["min"] < int(v):
            f.sp["check"].append(("Minimum greens", "Phase %s has a minimum green of %s s, under its limit of %s s on Form VI." % (p, x["min"], v)))
    if used:
        f.usual.append("Form VI: minimum green limits%s: %s." % (f.of, "; ".join("%s s for %s" % (v, ", ".join(l)) for v, l in used.items())))
    if ask:
        f.todo(F, "Minimum green limits" + (" of phases " + ", ".join(ask) if used else "") + ", and window times if used")
    else:
        f.todo(F, "Window times if used")


def grid(f, ph):
    ig = {k: v for k, v in f.sp["ig"].items() if k[0] in ph and k[1] in ph}
    if not ig:
        f.todo("Form VII", "Conflicts: there are no intergreens on the drawing and no traffic model")
        f.todo("Form VIII", "Intergreens")
        return
    for c in f.sp["conflicts"]:
        a, b = sorted(c, key=LETTERS.index)
        if a in ph and b in ph:
            for x, y in ((a, b), (b, a)):
                f.put("Form VII", phase_col(y, 3) + str(5 + LETTERS.index(x)), "C", "Conflicts")
    for (a, b), v in ig.items():
        f.put("Form VIII", phase_col(b, 3) + str(5 + LETTERS.index(a)), v, "Intergreens")
    u, top = f.u, max(ig.values())
    if u["limit"]:
        f.put("Form VIII", "AC40", int(u["limit"]), "Minimum intergreen limit", f.who)
    first = max(top - 3, 0) if u["first"] == U.LONGEST else int(u["first"]) if u["first"] else None
    f.put("Form VIII", "AC42", first, "Starting intergreen", f.who)
    said = ["limit %s" % u["limit"]] * bool(u["limit"]) + ["starting intergreen %s s%s" % (first, ", the longest (%s s) less the amber" % top if u["first"] == U.LONGEST else "")] * (first is not None)
    if said:
        f.usual.append("Form VIII: %s%s." % (" and ".join(said), f.of))
    want = ["minimum intergreen limit"] * (not u["limit"]) + ["starting intergreen"] * (first is None)
    if want:
        f.todo("Form VIII", " and ".join(want).capitalize())
    least = str(f.d.get("limit") or "").strip()
    if least.isdigit():
        for (a, b), v in ig.items():
            f.put("Form IX", phase_col(b, 3) + str(5 + LETTERS.index(a)), int(least), "Minimum intergreens", "details entered")
        f.usual.append("Form IX: every minimum intergreen is %s s." % int(least))
        low = ["%s to %s (%s s)" % (a, b, v) for (a, b), v in sorted(ig.items()) if v < int(least)]
        if low:
            f.sp["check"].append(("Intergreens", "Shorter than the minimum of %s s on Form IX: %s." % (int(least), ", ".join(low))))
    else:
        f.todo("Form IX", "Minimum intergreens")
    if least.isdigit() and u["limit"].isdigit() and 0 < int(u["limit"]) != int(least):
        f.sp["check"].append(("Intergreens", "The minimum is %s s on Form IX but the limit for all is %s s on Form VIII." % (least, u["limit"])))
    f.todo("Form X", "Lamp monitoring and extended intergreens")


def use(f, ph, st):
    F = "Form XII"
    for i, s in enumerate(st):
        if s["red"] or s["phases"]:
            for p in s["phases"]:
                f.put(F, phase_col(p, 11) + str(5 + i), "Y", "Phases in each stage")
    if st:
        f.todo(F, "Reversion demands")
    D = f.sp["delays"]
    for i, (p, a, b, v) in enumerate(D[:50]):
        cs, r = (("B", "D", "H", "K", "N") if i < 25 else ("S", "U", "Y", "AB", "AE")), str(5 + i % 25)
        for c, x in zip(cs, (i + 1, p, a, b, v)):
            f.put("Form XI", c + r, x, "Phase delays")
    if len(D) > 50:
        f.sp["check"].append(("Phase delays", "There are %d phase delays; the form has room for 50." % len(D)))
    if 1 < len(st) <= 8:
        for i, s in enumerate(st):
            f.put("Form XIII", book.col(15 + i) + "5", s["no"], "Stage numbers")
            f.put("Form XIII", "N" + str(6 + i), s["no"])
    if st:
        f.todo("Form XIII", "Prohibited stage moves: a blank means allowed")


def timings(f, ph):
    F = "Form XVII"
    for (name, g), (l, r) in zip(f.sp["maxima"], (("B", "T"), ("D", "V"), ("F", "X"), ("H", "Z"))):
        for p, v in g.items():
            if p in ph and ph[p]["type"] not in PEDS and v:
                i = LETTERS.index(p)
                f.put(F, (l if i < 16 else r) + str(8 + i % 16), v, "Phase maxima")
    if f.sp["maxima"]:
        sets = "; ".join("Max Set-%s: %s" % ("ABCD"[i], n) for i, (n, _) in enumerate(f.sp["maxima"]))
        f.comment(F, "E33", sets + ". The longest green of each phase in the traffic model.")
        f.usual.append("Form XVII: %s. Each maximum is the phase's green in the model." % sets)
    else:
        f.todo(F, "Phase maxima")
    v = f.u["extend"]
    if v:
        on = [p for p, x in ph.items() if x["type"] not in PEDS]
        for p in on:
            i = LETTERS.index(p)
            f.put(F, ("R" if i < 16 else "AJ") + str(8 + i % 16), float(v) if "." in v else int(v), "Global phase extensions", f.who)
        if on:
            f.usual.append("Form XVII: every vehicle phase is extended by %s s%s, which overrides the extensions of its detectors." % (v, f.of))
    f.todo("Form XVI", "Fixed time mode: the form comes set to option A")


def detectors(f):
    D, T = f.sp["detectors"], f.sp["kinds"]
    if not D:
        f.todo("Form XVIII", "Detectors: none were found on the drawing")
        return
    for i, k in enumerate(T[:19]):
        r = str(7 + i)
        f.put("Form XVIII", "B" + r, i + 1)
        f.put("Form XVIII", "C" + r, k["kind"], "Detector types", "drawing")
        f.put("Form XVIII", "L" + r, f.u["det"][U.kind(k, True)].get("make"), "Detector makes", f.who)
        f.put("Form XVIII", "V" + r, "%d on the drawing" % k["n"])
    if len(T) > 19 or len(D) > 248:
        f.sp["check"].append(("Detectors", "There are more detectors than the forms have room for."))
    used, groups, lack, said = 0, [], {}, {}
    for x in D[:248]:                                          # the fault times, each different pair a group
        q = f.u["det"][U.kind(x)]
        g = (q.get("active", ""), q.get("inactive", ""))
        if any(g) and g not in groups:
            groups.append(g)
    if len(groups) > 8:
        f.sp["check"].append(("Detectors", "There are more than 8 different sets of fault times; Form XVIII has room for 8."))
    for i, g in enumerate(groups[:8]):
        for c, v in zip(("S", "AA"), g):
            f.put("Form XVIII", c + str(29 + i), v and int(v), "Fault monitoring times", f.who)
    if groups:
        f.usual.append("Form XVIII: fault times%s: %s." % (f.of, "; ".join("group %d %s min active, %s h inactive" % (i + 1, a or "no", b or "no") for i, (a, b) in enumerate(groups[:8]))))
    for i, x in enumerate(D[:248]):
        used = x["no"] or used + 1
        F, r = "Form XVIII(%s)" % "abcdefgh"[i // 31], str(7 + i % 31)
        f.put(F, "B" + r, used)
        f.put(F, "D" + r, x["name"], "Detectors", "drawing")
        f.put(F, "AF" + r, x["where"], "Distances from the stop line (FSL)" if x["where"].endswith("FSL") else "", "drawing")
        f.put(F, "N" + r, x["type"])
        f.put(F, "O" + r, x["no"], "MOVA numbers", "drawing")
        f.put(F, "Q" + r, x["dem"], "Phases demanded and extended", "drawing")
        f.put(F, "S" + r, x["ext"])
        k = U.kind(x)
        q, n = f.u["det"][k], dict(U.KINDS)[k]
        for c, key, what in (("U", "ext", "Extension times"), ("Y", "call", "Call delays"), ("AA", "cancel", "Cancel delays")):
            v = q.get(key) if key != "ext" or x["ext"] else ""
            f.put(F, c + r, v and (float(v) if "." in v else int(v)), what, f.who)
            if v:
                said.setdefault((what, v), {})[n] = 1
            elif key != "ext" or x["ext"]:
                lack.setdefault(what, {})[n] = 1
        g = (q.get("active", ""), q.get("inactive", ""))
        if q.get("mode") and g in groups[:8]:
            f.put(F, "AC" + r, "%s%d" % (q["mode"], groups.index(g) + 1), "Fault modes and groups", f.who)
            said.setdefault(("Fault modes", "%s%d" % (q["mode"], groups.index(g) + 1)), {})[n] = 1
        else:
            lack.setdefault("Fault modes and groups", {})[n] = 1
    for what in dict.fromkeys(w for w, _ in said):
        f.usual.append("Form XVIII(a) on: %s%s: %s." % (what.lower(), f.of, "; ".join("%s%s for %s" % (v, "" if "Fault" in what else " s", ", ".join(n).lower().replace("(sl)", "(SL)").replace("mova", "MOVA")) for (w, v), n in said.items() if w == what)))
    f.usual.append("Form XVIII(a) on: each vehicle detector demands and extends its own phase.")
    if any(not f.u["det"][U.kind(k, True)].get("make") for k in T):
        f.todo("Form XVIII", "Detector makes")
    if any(not any(f.u["det"][U.kind(x)].get(c) for c in ("active", "inactive")) for x in D):
        f.todo("Form XVIII", "Fault monitoring times")
    for what, n in lack.items():
        f.todo("Form XVIII(a)", what + (": " + ", ".join(n).lower().replace("(sl)", "(SL)").replace("mova", "MOVA") if said else ""))
    fast = [p for p in dict.fromkeys(x["dem"] for x in D if x["fast"]) if p]
    for i, p in enumerate(fast[:16]):
        f.put("Form XX", "G" + str(8 + i), p, "Phases with speed loops", "drawing")
    if fast:
        f.put("Form XX", "AC5", min(len(fast), 16))
        f.todo("Form XX", "Equipment, loop spacing, assessor types and extra intergreens")


def linking(f):
    P = f.sp["plans"]
    if not P:
        return
    for i, p in enumerate(P[:16]):
        F = "Form XXI" + ("" if i < 2 else "(%s)" % "abcdefg"[i // 2 - 1])
        o = 2 + 16 * (i % 2)
        def at(k, r): return book.col(o + k) + str(r)
        many = len({x["stream"] for x in P}) > 1
        f.put(F, book.col(4 + 16 * (i % 2)) + "4", p["name"] + (", stream %d" % p["stream"] if many else ""), "Timing plans")
        for k, v in ((0, [x for x in dict.fromkeys(q["name"] for q in P)].index(p["name"]) + 1), (4, p["stream"]), (8, int(p["offset"])), (12, int(p["cycle"]))):
            f.put(F, at(k, 7), v)
        for j, (t, s) in enumerate(p["moves"][:32]):
            c, r = 8 * (j // 16), 10 + j % 16
            for k, v in ((0, j + 1), (2, int(t)), (4, "B"), (6, s)):
                f.put(F, at(c + k, r), v)
    f.usual.append("Form XXI: plan times are when each stage change starts in the model's cycle, all as immediate moves (B).")
    if not f.u["times"]:
        f.todo("Form XIV", "Timetable: when each timing plan and maximum set is used")


def timetable(f):
    """What comes in when. A period that the model does not have is left out."""
    n, missing = 0, []
    plans, maxima = list(dict.fromkeys(p["name"] for p in f.sp["plans"])), [m for m, _ in f.sp["maxima"]][:4]
    for day, at, fn, v, what in f.u["times"]:
        name, said = U.FUNCTIONS[fn][1], v
        if v in U.PERIODS and fn in ("1", "2b"):
            have = plans if fn == "1" else maxima
            if v not in have:
                missing += [v] if v not in missing else []
                continue
            said, v = ", " + v, have.index(v) + 1 if fn == "1" else "ABCD"[have.index(v)]
        else:
            said, v = " " + v if v else "", int(v) if v.isdigit() else v
        if n == U.ROWS:
            break
        F, r = "Form XIV" + U.SHEETS[n // U.LINES], str(6 + n % U.LINES)
        n += 1
        h, m, s = (int(x) for x in U.clock(at).split(":"))
        for c, x in zip(("B", "D", "H", "J", "L", "N", "V", "X"), (n, int(day), h, m, s, what or name + said, int(fn) if fn.isdigit() else fn, v)):
            f.put(F, c + r, x, "Timetable", f.who)
    if missing:
        f.sp["check"].append(("Timetable", "%s: in the timetable, but there are no timings for it in a traffic model, so left out of Form XIV." % ", ".join(missing)))
    if n:
        f.usual.append("Form XIV: the days and times%s, %d of them." % (f.of, n))
    elif f.u["times"]:
        f.todo("Form XIV", "Timetable: nothing in it is in the model")


def panel(f, ph, st):
    run = [s for s in st if not s["red"]]
    if f.sp["mova"]:
        for i, s in enumerate(run[:25]):
            r = str(6 + i)
            f.put("Form XXIV", "X" + r, s["no"], "Green confirm stages")
            f.put("Form XXIV", "AA" + r, ", ".join(s["phases"]))
        f.todo("Form XXIV", "Control and reply words")
    if not run:
        return
    f.put("Form XXV", "E7", 0, "Manual panel buttons")
    for i, s in enumerate(run[:10]):
        r = str(8 + i)
        f.put("Form XXV", "E" + r, i + 1)
        f.put("Form XXV", "H" + r, s["no"])
        f.put("Form XXV", "L" + r, "Phases " + ", ".join(s["phases"]))
    f.usual.append("Form XXV: one manual button for each stage, in order.")
    f.todo("Form XXV", "Auxiliary indicators and switches")


def people(f, ph):
    P = [(p, x) for p, x in ph.items() if x["type"] in PEDS]
    F, tactile = "Form XXVII", "Y" if f.sp["tactile"] else None
    for i, (p, x) in enumerate(P[:13]):
        c = book.col(21 + i)
        f.put(F, c + "12", p, "Pedestrian phases")
        f.put(F, c + "13", x["type"])
        o = 14 if x["type"] in ("PU", "TN") else 22 if x["type"] == "CD" else 18
        for k, key in enumerate(("red", "min", "clear", "last")):
            f.put(F, c + str(o + k), x.get(key), "Pedestrian periods")
        f.put(F, c + "30", tactile, "Tactile signals", "drawing")     # the form offers Y or nothing
    if P:
        if any("clear" not in x for _, x in P):
            f.todo(F, "Pedestrian periods")
        f.todo(F, "Audible signals" + ("" if f.sp["pbu"] else ", tactile signals") + ", and kerbside and on-crossing detector times")
        if any("clear" in x for _, x in P):
            f.usual.append("Form XXVII: clearance is the pedestrian intergreen less the 2 s of red and amber, with up to 3 s of it all red (far side).")
    if f.sp["alone"] and P:
        f.put("Form XXVIII", "J4", f.d.get("name"), "Crossing", "details entered")
        T = [(p, x) for p, x in ph.items() if x["type"] not in PEDS]
        p, x = P[0]
        f.put("Form XXVIII", "Z9", max((y.get("min") or 0 for _, y in T), default=0), "Vehicle minimum")
        f.put("Form XXVIII", "Z10", max((g.get(q, 0) for _, g in f.sp["maxima"][:1] for q, _ in T), default=0), "Vehicle maximum")
        o = {"PU": 15, "TN": 15, "CD": 24}.get(x["type"], 19)
        f.put("Form XXVIII", "Z%d" % o, x.get("min"), "Invitation to cross")
        f.todo("Form XXVIII", "The other periods of the crossing")


def power(f):
    q = f.sp["power"]
    if not q:
        return
    for r, k in ((5, "controllers"), (9, "above"), (10, "tactile"), (11, "signs"), (13, "near")):
        f.put("Form XXXII", "Q%d" % r, q[k] or None, "Quantities", "drawing")
    if q["far"]:
        f.put("Form XXXII", "Q14", q["buttons"] or None, "Quantities", "drawing")
    if q["vehicle"] + q["far"]:
        f.put("Form XXXII", "Q19", q["vehicle"] + q["far"], "Quantities", "drawing")
        f.usual.append("Form XXXII: signal heads and wait lamps are counted as LED.")
    f.todo("Form XXXII", "Watts of each item, drive cards and detector packs")


def notes(f, source):
    F, sh = "Form III", f.b.sheets["Form III"]
    issue = f.d.get("issue")
    sh.set("B4", ("Issue %s: " % issue if issue else "") + "filled in by Mini Signals from " + (source or "the drawing") + (" and its traffic model." if f.sp["model"] else "."))
    lines = ["To be checked by the designer:"] + f.usual + f.sp["notes"] + ["%s: %s" % c for c in f.sp["check"]]
    rows = [r for l in lines for r in textwrap.wrap(l, 112, subsequent_indent="   ")]
    if len(rows) > 19:
        rows = rows[:18] + ["There are %d more lines of notes in the list Mini Signals saved with this workbook." % (len(rows) - 18)]
    for i, r in enumerate(rows):
        sh.set("B%d" % (15 + i), r)
    f.say(F, "Version and configuration notes", "Mini Signals")


def footers(f):
    """The issue, initials and date at the foot of each form that something has been put on."""
    day = (datetime.date.today() - datetime.date(1899, 12, 30)).days
    for form in list(f.done):
        sh = f.b.sheets[form]
        for label, v in (("Form Issue", f.d.get("issue")), ("Originator's initials", f.d.get("initials")), ("Date", day)):
            at = sh.find(label)
            ref = at and sh.after(at)
            if ref and book.split(ref)[1] > 20:
                sh.set(ref, v)
                sh.foot.add(ref)
                sh.date = ref if label == "Date" else sh.date


def spares(names):
    """[(section, "(a) to (c)")] for hidden sheets."""
    out = []
    for s in SECTIONS:
        l = [n[len(s):].strip() for n in names if section(n) == s]
        if l:
            out.append((s, l[0] if len(l) == 1 else "%s to %s" % (l[0], l[-1])))
    return out


def report(r, details, source):
    """The list saved beside the workbook."""
    out = ["Controller specification forms: " + (details.get("name") or "no site name"), "Filled in by Mini Signals from " + source, "", "FILLED IN"]
    for form, l in r["done"].items():
        out.append("  %-14s %s" % (form, "; ".join("%s (%s)" % q for q in l)))
    if r["hidden"] or r["spare"]:
        out += ["", "HIDDEN IN THE WORKBOOK (right-click a sheet's tab and choose Unhide to see them)"] + ["  %-14s %s" % (s, SECTIONS[s]) for s in r["hidden"]]
        out += ["  %-14s spare sheets, with nothing on them: %s" % (s, l) for s, l in spares(r["spare"])]
    for title, l in (("USUAL VALUES USED: CHECK THESE", r["usual"]), ("LOOK AT THESE", ["%s: %s" % c for c in r["check"]]), ("STILL TO FILL IN", ["%-14s %s" % c for c in r["left"]])):
        if l:
            out += ["", title] + ["  " + x for x in l]
    return "\n".join(out) + "\n"
