"""Fills in one section again in a workbook that Mini Signals filled in before, and leaves the rest of it alone.

The workbook holds a record of what was put in it. So everything the drawing has a value for is put
back as the drawing has it, even if it was changed by hand, and what has gone from the drawing goes from the form.
What the designer typed where the drawing has nothing is kept.
"""
import copy
import re

import book
import forms

PICTURE = re.compile(r"Stage \d+: |Site layout from the drawing$")
NAMED = re.compile(r"Mini Signals |(Diagram|Picture) 2\d{3}$")      # LibreOffice loses the descriptions but keeps the names


def ours(anchor): return bool(PICTURE.match(anchor[2]) or NAMED.match(anchor[1][1] or ""))


def said(v):
    """A value as the workbook would read it back."""
    if v is None:
        return ""
    s = str(v)
    try:
        return "%g" % float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) and (s == "0" or not s.startswith("0") or s.startswith("0.")) else s
    except ValueError:
        return s


def record(b, who, old=None, only=None):
    """What has been put in the book, to be kept in it. who: the junction."""
    r = old or {"sheets": {}, "drawn": {}, "whole": not only}     # not whole: filled in before there were records
    r["junction"] = who
    for n, s in b.sheets.items():
        if only and forms.section(n) != only or s.off:
            continue
        for key, have in (("sheets", {k: said(v) for k, v in s.put.items()}), ("drawn", dict(s.drawn))):
            r[key].pop(n, None)
            if have or only:
                r[key][n] = have
    return r


def knows(rec, name):
    """Whether the record says what was put on a sheet, if anything."""
    return bool(rec) and (rec.get("whole", False) or name in rec["sheets"])


def differ(b, blank, sp, details):
    """{section: whether the drawing now has something else for it than the workbook, or None if only its pictures could say}. blank is not to be used again."""
    rec = b.record()
    forms.fill(blank, copy.deepcopy(sp), details, sp.get("area") and "", {s["no"]: "" for s in sp["stages"] if s.get("window")}, look=True)
    windows = any(s.get("window") for s in sp["stages"])
    seen = {"Form IV"} | ({"Form V", "Form XXXIII"} if windows else set())     # pictures of the drawing: not looked at here
    out = {}
    for n, s in blank.sheets.items():
        sec, now = forms.section(n), {k: said(v) for k, v in s.put.items() if k not in s.foot}
        if sec == "Form III":                              # the notes follow the rest, and say which drawing it was
            continue
        if knows(rec, n):
            old = {k: v for k, v in rec["sheets"].get(n, {}).items() if k not in s.foot}
            cur = {k: said(b.sheets[n].text(k)) for k in set(old) | set(now)}
            new = any(cur[k] != now.get(k, "") and (now.get(k) or cur[k] == old.get(k, said(s.text(k)))) for k in cur)
            new = new or not windows and sec in ("Form V", "Form XXXIII") and rec["drawn"].get(n, {}) != s.drawn
        else:
            new = any(said(b.sheets[n].text(k)) != v for k, v in now.items())
            if s.drawn:
                seen.add(sec)                              # no record of what its pictures were
        out[sec] = out.get(sec) or new
    return {k: v or (None if k in seen else False) for k, v in out.items()}


def update(b, blank, sp, details, only, who, layout=None, windows=None, source=""):
    """Fill in one section of the filled-in Book b, ready to save. blank: the Book of blank forms.
    Returns what forms.fill says, with "changed" (cells and pictures), "kept", "replaced", "shown" and "unsure"."""
    rec = b.record()
    b.spare_ids()
    r = forms.fill(b, sp, details, layout, windows, source, only=only)
    n_changed, pictures, kept, replaced, unsure, show, foot = 0, 0, [], [], [], [], False
    keep = record(b, who, copy.deepcopy(rec), only)
    for name, s in b.sheets.items():
        if forms.section(name) != only:
            continue
        sure, plain = knows(rec, name), blank.sheets[name]
        base = rec["sheets"].get(name, {}) if sure else {}
        s.xml, plain.xml                                       # a sheet with nothing to put on it has not been read yet
        if s.put or s.shapes:
            show.append(name)
        for ref in sorted(set(s.put) | set(base), key=lambda q: book.split(q)[::-1]):
            new, cur = said(s.put.get(ref)), said(s.text(ref))
            was = base.get(ref, said(plain.text(ref)))
            if new == cur or not s.free(ref):
                s.put.pop(ref, None)
                continue
            if sure and cur != was and not new:                # typed by hand, and the drawing has nothing for it
                s.put.pop(ref, None)
                kept.append("%s %s: %s" % (name, ref, cur or "emptied"))
                continue
            if cur and cur != was and new:
                replaced.append("%s %s: %s, was %s" % (name, ref, new, cur))
            if ref not in s.put:
                s.put[ref] = None                              # it has gone from the drawing
            if ref == s.date and (cur == was or not sure):     # a new day alone is no reason to save
                foot = True
            else:
                n_changed += 1
        if not sure:
            unsure += ["%s %s" % (name, ref) for ref in s.cells if ref not in s.put and ref not in s.foot and s.free(ref)
                       and s.text(ref) and s.text(ref) != plain.text(ref) and ref not in keep["sheets"].get(name, {})]
        here = b.anchors(s)
        mine = [a[0] for a in here if ours(a)]
        s.clear, s.lose = False, []
        if s.shapes or mine:                                   # drawn again each time, as there is no telling if they were touched
            examples = {q for _, q, _ in blank.anchors(plain)} if only == "Form V" else ()
            s.lose = mine + [a[0] for a in here if a[1] in examples and not ours(a)]
            pictures += 1
    r.update(changed=n_changed, pictures=pictures, kept=kept, replaced=replaced, unsure=unsure, foot=foot, shown=[], sure=all(knows(rec, n) for n in b.sheets if forms.section(n) == only))
    if n_changed or pictures:
        r["shown"] = b.unhide(show)
        b.keep(keep)
    return r


def report(r, only, day):
    """What to add to the list saved beside the workbook."""
    out = ["", "UPDATED ON %s: %s, %s" % (day, only, forms.SECTIONS[only])]
    for title, l in groups(r):
        out += ["  " + title] + ["    " + x for x in l]
    return "\n".join(out) + "\n"


def groups(r):
    n, p = r["changed"], r["pictures"]
    what = [x for x in ("%d cell%s" % (n, "" if n == 1 else "s") if n else "", "the pictures drawn again" if p else "") if x]
    return [(t, l) for t, l in (
        ("Changed", [" and ".join(what)] if what else []),
        ("Sheets that were hidden and now show", r["shown"]),
        ("Changed by hand since, and replaced" if r["sure"] else "Replaced", r["replaced"]),
        ("Typed by hand and kept, as the drawing has nothing for them", r["kept"]),
        ("Not touched: typed by hand, or left from an earlier fill. Check these", r["unsure"]),
        ("Usual values used: check these", r["usual"]), ("Look at these", ["%s: %s" % c for c in r["check"]]),
        ("Still to fill in", ["%s: %s" % c for c in r["left"]])) if l]
