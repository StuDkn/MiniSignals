"""Usual values: what a council asks for on every set of forms, kept as sets that are chosen by name.

A set is {"veh", "arrow", "ped", "ped_long", "limit", "first", "extend": text, "det": {kind of detector: {column: text}},
"times": [[day type, "HH:MM:SS", function, plan or parameter, what it does]]}. Anything empty is left empty on the forms.
"""
import copy
import re

LIMITS = (("veh", "Vehicle phases, minimum green limit (s)"), ("arrow", "Arrow phases, minimum green limit (s)"),
          ("ped", "Pedestrians, crossing under 9 m (s)"), ("ped_long", "Pedestrians, crossing 9 m or more (s)"),
          ("limit", "Minimum intergreen limit (s)"), ("first", "Starting intergreen (s)"), ("extend", "Extension for whole phases (s)"))
LONGEST = "Longest less 3 s"
TIPS = {"veh": "Form VI. The shortest minimum green that can be set on the controller.",
        "arrow": "Form VI, for filter and indicative arrows.",
        "ped": "Form VI. The length of each crossing comes from the traffic model.",
        "limit": "Form VIII. 5 for 5 s, 0 for the same as each intergreen, or -1, -2 or -3 for that much less.",
        "first": "Form VIII. It must not include the amber. \"%s\" takes the 3 s of amber off the longest intergreen." % LONGEST,
        "extend": "Form XVII, for each vehicle phase. It overrides the detectors' own extensions, so the form advises leaving it empty."}
KINDS = (("loop", "Vehicle loops"), ("stop", "Stop line loops (SL)"), ("mova", "MOVA loops"), ("speed", "Speed loops"), ("above", "Above ground"),
         ("push", "Push buttons"), ("kerb", "Kerbside"))
COLUMNS = (("make", "Make and model"), ("ext", "Extension (s)"), ("call", "Call delay (s)"), ("cancel", "Cancel delay (s)"), ("mode", "If it fails"),
           ("active", "Active (min)"), ("inactive", "Inactive (hours)"))
NOT_FOR = {("push", "ext"), ("kerb", "ext"), ("stop", "make"), ("speed", "make")}        # these have no such cell; makes go by the type of loop
MODES = {"A": "A: acts as demand", "I": "I: no demand", "Y": "Y: input still used"}
DAYS = {"8": "Every day", "9": "Monday to Friday", "10": "Monday to Saturday", "1": "Monday", "2": "Tuesday", "3": "Wednesday", "4": "Thursday",
        "5": "Friday", "6": "Saturday", "7": "Sunday"}
PERIODS = ("AM peak", "PM peak", "Off peak")
# what Form XIV can bring in: how it is listed here, what it is called on the form, and what there is to choose from
FUNCTIONS = {"0": ("0: Isolate controller", "Isolate controller", ()),
             "1": ("1: Introduce plan", "Timing plan", PERIODS),
             "2": ("2: Introduce event", "Event", ()),
             "2a": ("2a: Switch input or output", "Switch input/output", ("Active", "Inactive", "Normal")),
             "2b": ("2b: Maximum greens", "Maximum greens", (*PERIODS, "Standard", "Alternative")),
             "2c": ("2c: Switch a sign", "Switch sign", ("On", "Off")),
             "2d": ("2d: Phase or stage in or out", "Switch phase/stage", ("In", "Out")),
             "2e": ("2e: Part time mode", "Part time mode", ("To", "From"))}
LINES, SHEETS = 32, ("", "(a)", "(b)", "(c)", "(d)", "(e)", "(f)", "(g)")       # of Form XIV
ROWS = LINES * len(SHEETS)


def blank(): return {**{k: "" for k, _ in LIMITS}, "det": {k: {} for k, _ in KINDS}, "times": []}


def whole(s):
    """A set with a place for everything."""
    out = blank()
    out.update(copy.deepcopy({k: v for k, v in (s or {}).items() if k in out}))
    out["det"] = {k: dict(out["det"].get(k) or {}) for k, _ in KINDS}
    out["times"] = [q for x in out["times"] for q in ([x] if len(x) == 5 else earlier(x, (s or {}).get("do", ("plan", "max"))))]
    return out


def earlier(x, do):
    """A time as it was first kept, [day, time, period], as the lines it put on the form."""
    day, at, period = x
    if period == "No timing plan":
        return [[day, clock(at), "0", "", ""]]
    return [[day, clock(at), fn, period, ""] for k, fn in (("plan", "1"), ("max", "2b")) if k in do]


def sets(mine):
    """{name: set}"""
    return {n: whole(s) for n, s in (mine or {}).items()}


def clock(s):
    """A time as HH:MM:SS, or as it was typed if it is not one."""
    m = re.fullmatch(r"(\d{1,2})[:.](\d\d)(?:[:.](\d\d))?", s.strip(), re.ASCII)
    return "%02d:%s:%s" % (int(m[1]), m[2], m[3] or "00") if m and int(m[1]) < 24 and int(m[2]) < 60 and int(m[3] or 0) < 60 else s.strip()


def in_order(times):
    """The times by day, then by the clock."""
    days = list(DAYS)
    return sorted(times, key=lambda x: (days.index(x[0]) if x[0] in days else 99, clock(x[1])))


def number(s, lo, hi, whole_=True):
    return bool(re.fullmatch(r"-?\d+" if whole_ else r"\d+(\.\d)?", s, re.ASCII)) and lo <= float(s) <= hi


def wrong(s):
    """What is wrong with what has been typed in a set, or ''."""
    for k, name in LIMITS:
        v, lo, hi = s[k], *{"limit": (-3, 99), "extend": (0, 99)}.get(k, (1, 99))
        if v and not (k == "first" and v == LONGEST) and not number(v, lo, hi, k != "extend"):
            return "%s: type a number from %d to %d, or leave it empty." % (name.replace(" (s)", ""), lo, hi)
    for k, name in KINDS:
        for c, title in COLUMNS:
            v = s["det"][k].get(c, "")
            if v and (c == "mode" and v not in MODES or c not in ("make", "mode") and not number(v, 0, 999, c in ("active", "inactive"))):
                return "%s, %s: type a number, or leave it empty." % (name, title.split(" (")[0].lower())
    if len(s["times"]) > ROWS:
        return "The timetable has room for %d times." % ROWS
    for i, (day, at, fn, v, what) in enumerate(s["times"], 1):
        if day not in DAYS:
            return "Timetable, line %d: choose the days." % i
        if not re.fullmatch(r"\d\d:\d\d:\d\d", clock(at)):
            return "Timetable, line %d: type the time as hours, minutes and seconds, such as 07:30:00." % i
        if fn not in FUNCTIONS:
            return "Timetable, line %d: choose a function." % i
        if fn == "1" and v not in PERIODS and not number(v, 0, 99):
            return "Timetable, line %d: choose the period whose plan comes in, or type a plan number." % i
        if fn == "2b" and v not in FUNCTIONS[fn][2] and not re.fullmatch("[A-H]", v):
            return "Timetable, line %d: choose the maximum greens, or type a set from A to H." % i
        if fn not in ("0", "1", "2b") and not (v or what):
            return "Timetable, line %d: say what is switched." % i
    return ""


def kind(x, by_type=False):
    """Which of KINDS a detector of gather's is, or a type of detector (Form XVIII), which goes by the kind alone."""
    k, role = x["kind"], "" if by_type else x["role"]
    if k.startswith("Push"):
        return "push"
    if k.startswith("Kerb"):
        return "kerb"
    if k.startswith("Above"):
        return "above"
    if not by_type and x["fast"]:
        return "speed"
    return "stop" if re.match(r"SL", role) else "mova" if "MOVA" in k else "loop"
