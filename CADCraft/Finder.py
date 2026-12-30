"""Finds ribbon buttons by what is typed: every word must be in the button's name, help, tab or command, and names count most.
No window in it, so it can be tested by itself (Tools/test_finder.py)."""
import difflib
import re

# other words people use -> a word the ribbon uses
SAME = {"manhole": "chamber", "lamp": "signal", "lamps": "signal", "traffic light": "signal head", "traffic lights": "signal head",
        "post": "pole", "column": "pole", "boq": "quantities", "bill": "quantities", "price": "cost", "prices": "cost",
        "legend": "key", "blister": "tactile", "guardrail": "railing", "guard rail": "railing", "barrier": "railing",
        "autotrack": "swept path", "tracking": "swept path", "linsig": "traffic model", "simulation": "traffic model",
        "animation": "traffic model", "vissim": "traffic model", "3d": "traffic model", "its1827": "controller forms", "its1827e": "controller forms",
        "specification": "controller forms", "pushbutton": "push button", "colour": "settings", "color": "settings", "camera": "detector",
        "radar": "detector", "north arrow": "north point", "title": "title block", "openstreetmap": "base map", "ordnance survey": "base map", "os map": "base map", "postcode": "base map", "speed bump": "hump"}


def command(b):
    return (b.get("cmd") or "").replace("^C^C", "").lstrip("_")


def entries(panels, general=(), extra=()):
    """[{button, name, tab, words}] for every button, those inside a button's list of choices, and extra ones."""
    out, seen = [], set()

    def add(b, tab, parent=""):
        c = command(b)
        if not c or c.upper() in seen:
            return
        seen.add(c.upper())
        name = b.get("text") or c
        if parent and parent.lower() not in name.lower():
            name = parent + ": " + name
        out.append({"button": b, "cmd": c, "name": name, "tab": tab, "help": b.get("help") or ""})
        for o in b.get("options") or ():
            add(o, tab, name)
    for p in panels:
        for row in p["rows"]:
            for b in row:
                add(b, p["name"].replace("Miscallaneous", "Miscellaneous"))
    for b in list(general) + list(extra):
        add(b, "Every tab")
    return out


def words(s):
    return re.findall(r"[a-z0-9][a-z0-9.\-]*", s.lower())


def score(e, asked):
    """How well an entry answers the words asked, higher is better; 0 if a word is nowhere in it."""
    name, tab, helps, total = words(e["name"]), words(e["tab"]), words(e["help"]), 0
    cmd = e["cmd"].lower()
    for i, w in enumerate(asked):
        if w in name:
            total += 100
        elif any(n.startswith(w) for n in name):
            total += 80
        elif cmd == w:
            total += 120
        elif len(w) > 2 and any(w in n for n in name):
            total += 40
        elif len(w) > 2 and w in cmd:
            total += 30
        elif any(t.startswith(w) for t in tab):
            total += 20
        elif any(h.startswith(w) for h in helps):
            total += 10
        else:
            return 0
        if name and i < len(name) and name[i].startswith(w):    # typed in the order of the name
            total += 15
    return total - 0.5 * len(name)


def swap(text):
    for k in sorted(SAME, key=len, reverse=True):
        t = re.sub(r"\b%s\b" % re.escape(k), SAME[k], text)
        if t != text:
            return t
    return text


def find(es, text):
    """The entries that match, best first. With none, other words for the same thing are tried, then near spellings."""
    text = " ".join(text.lower().split())
    if not words(text):
        return []

    def look(t):
        got = [(score(e, words(t)), -i) for i, e in enumerate(es)]
        return [es[-i] for s, i in sorted(got, reverse=True) if s > 0]
    out, other = look(text), swap(text)
    if other != text:
        out += [e for e in look(other) if e not in out]
    if out:
        return out
    known = sorted({w for e in es for w in words(e["name"] + " " + e["tab"]) if len(w) > 2})
    near = [(difflib.get_close_matches(w, known, 1, 0.7) or [w])[0] if len(w) > 3 else w for w in words(text)]
    return look(" ".join(near))
