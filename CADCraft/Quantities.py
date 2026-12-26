"""Quantities and cost: the sums behind the Quantities and Cost window.

MSQuantities (MiniSignals.lsp) measures the drawing into ms-quantities.csv; this
turns it into priced rows. No window here, so it can be tested on its own."""
import csv
import json
import os
import re

SECTIONS = ["Signal equipment", "Ducting", "Detector loops", "Street furniture", "Road markings",
            "Surfacing and kerbs", "Permanent signs", "Sign Builder signs", "Advisory signs", "Temporary signs",
            "Traffic management signs", "Traffic management equipment", "Other items"]
EXTRA = "Other items"
UNITS = {"m2": "m\u00b2"}


class Row:
    """One line of the list. info: it measures again what other rows count, so
    it does not need a rate; extra: typed by hand, with its rate kept beside it."""

    def __init__(self, section, order, item, kind, qty, unit, info=False, extra=None):
        self.section, self.order, self.item, self.kind = section, order, item, kind
        self.qty, self.unit, self.info, self.extra = qty, unit, info, extra

    @property
    def key(self):
        return "|".join((self.section, self.item, self.kind, self.unit))

    @property
    def count(self):
        """The quantity as shown and priced: whole numbers of things, 0.1 of a length or area."""
        return round(self.qty) if self.unit == "No." else round(self.qty, 1 if self.extra is None else 3)

    @property
    def text(self):
        return "%d" % self.count if self.unit == "No." else ("%.1f" if self.extra is None else "%g") % self.count


def number(text):
    """A number typed as 1200, 1,200.50 or \u00a31200; None when blank; ValueError when it is not one."""
    t = re.sub(r"[\u00a3,\s]", "", str(text or ""))
    if not t:
        return None
    if not re.fullmatch(r"\d+(\.\d*)?|\.\d+", t):
        raise ValueError(text)
    return float(t)


def rate(text):
    """A rate typed, to the penny, as it is shown; None when blank."""
    v = number(text)
    return None if v is None else round(v + 1e-9, 2)


def money(v):
    return "" if v is None else "{:,.2f}".format(v)


def sign_row(name, n, folder, layout, describe):
    """(row, face area in m2 or None) of a Sign Builder sign, from the settings saved beside its drawing."""
    try:
        with open(os.path.join(folder, name + ".json")) as f:
            sign = json.load(f)
        _d, w, h, _m = layout(sign)
        s = float(sign.get("x") or 100) / 4.0
        w, h = w * s, h * s
        return Row("Sign Builder signs", 10, describe(sign), "%d x %d mm" % (round(w), round(h)), n, "No."), w * h / 1e6
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError):
        return Row("Sign Builder signs", 20, "Sign " + name, "size not known", n, "No."), None


def read(path, folder, layout, describe):
    """(drawing, its folder, rows, notes) from the file MSQuantities writes."""
    dwg, where, rows, notes, area = "", "", [], [], 0.0
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        for r in csv.reader(f):
            if not r:
                continue
            if r[0] == "Drawing":
                dwg = r[1]
            elif r[0] == "Folder":
                where = r[1]
            elif r[0] == "Note":
                notes.append(r[1])
            elif r[0] == "Qty":
                rows.append(Row(r[1], int(r[2]), r[3], r[4], float(r[5]), r[6], r[7] == "Y"))
            elif r[0] == "Sign":
                row, a = sign_row(r[1], int(r[2]), folder, layout, describe)
                same = next((x for x in rows if x.key == row.key), None)
                if same:
                    same.qty += row.qty
                else:
                    rows.append(row)
                area += (a or 0.0) * int(r[2])
    if area:
        rows.append(Row("Sign Builder signs", 90, "Total sign face area", "", area, "m2", True))
    return dwg, where, in_order(rows), notes


def in_order(rows):
    at = {s: i for i, s in enumerate(SECTIONS)}
    return sorted(rows, key=lambda r: (at.get(r.section, len(at)), r.section, r.order) +
                  (("", "") if r.extra is not None else (r.item, r.kind)))


def rate_of(row, rates):
    return row.extra.get("rate") if row.extra is not None else rates.get(row.key)


def cost_of(row, rates):
    """The row's cost to the penny, or None with no rate."""
    r = rate_of(row, rates)
    return None if r is None else round(row.count * r + 1e-9, 2)


def totals(rows, rates, prelims, contingency):
    """The items, preliminaries, contingency (on both) and total, and how many rows have no rate."""
    items = sum(cost_of(r, rates) or 0.0 for r in rows)
    pre = round(items * prelims / 100.0 + 1e-9, 2)
    con = round((items + pre) * contingency / 100.0 + 1e-9, 2)
    return {"items": round(items, 2), "prelims": pre, "contingency": con, "total": round(items + pre + con, 2),
            "missing": sum(1 for r in rows if not r.info and rate_of(r, rates) is None)}


def ticked(row, off):
    """Whether a row is ticked for the report. off: the headings and row keys unticked; an added
    item keeps its own, as two can have the same name."""
    return row.section not in off and not (row.extra.get("out") if row.extra is not None else row.key in off)


def reported(rows, rates, off, priced=False):
    """The rows that go in the report and the totals: the ticked ones, and with priced only those with a rate."""
    return [r for r in rows if ticked(r, off) and not (priced and rate_of(r, rates) is None)]


def tick(row, off, on):
    """Tick or untick one row, whatever its heading was."""
    if row.extra is not None:
        row.extra.pop("out", None)
        if not on:
            row.extra["out"] = True
    elif on:
        off.discard(row.key)
    else:
        off.add(row.key)


def flip(rows, off, row):
    """Change one row's tick. Under an unticked heading the others stay out."""
    on = not ticked(row, off)
    if row.section in off:
        off.discard(row.section)
        for r in rows:
            if r.section == row.section:
                tick(r, off, False)
    tick(row, off, on)


def flip_all(rows, off, sections):
    """Change the ticks of whole headings together: all on, or all off when they are all on already."""
    mine = [r for r in rows if r.section in sections]
    on = not all(ticked(r, off) for r in mine)
    for r in mine:
        tick(r, off, True)
    off -= set(sections)
    if not on:
        off |= {r.section for r in mine}                   # what is drawn later under it stays out too


def read_rates(path):
    """({key: rate}, lines that could not be read) from a rates CSV: Section, Item, Type, Unit, Rate."""
    out, bad = {}, []
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        for i, r in enumerate(csv.reader(f), 1):
            if not any(c.strip() for c in r) or [c.strip().lower() for c in r[:2]] == ["section", "item"]:
                continue
            try:
                sec, item, kind, unit, typed = (c.strip() for c in r[:5])
                v = rate(typed)
            except ValueError:
                bad.append(i)
                continue
            if v is not None:
                out["|".join((sec, item, kind, unit.replace("m\u00b2", "m2")))] = v
    return out, bad


def rate_rows(rows, rates):
    """The rates file: this drawing's rows, priced or not, then the other rates held."""
    out, seen = [["Section", "Item", "Type", "Unit", "Rate"]], set()
    for r in rows:
        if r.extra is None:
            seen.add(r.key)
            v = rates.get(r.key)
            out.append([r.section, r.item, r.kind, r.unit, "" if v is None else "%.2f" % v])
    return out + [k.split("|") + ["%.2f" % v] for k, v in sorted(rates.items()) if k not in seen]


def table(rows, rates, prelims, contingency):
    """The whole estimate as rows for a CSV file."""
    plain = lambda v: "" if v is None else "%.2f" % v
    out = [["Section", "Item", "Type", "Quantity", "Unit", "Rate", "Cost", "Note"]]
    for r in rows:
        out.append([r.section, r.item, r.kind, r.text, r.unit, plain(rate_of(r, rates)), plain(cost_of(r, rates)),
                    "Second measure" if r.info else ""])
    t = totals(rows, rates, prelims, contingency)
    out += [[], ["", "Items", "", "", "", "", plain(t["items"])],
            ["", "Preliminaries", "%g%%" % prelims, "", "", "", plain(t["prelims"])],
            ["", "Contingency", "%g%%" % contingency, "", "", "", plain(t["contingency"])],
            ["", "Total, excluding VAT", "", "", "", "", plain(t["total"])]]
    if t["missing"]:
        out.append(["", "%d item(s) have no rate and are not in the total" % t["missing"]])
    return out
