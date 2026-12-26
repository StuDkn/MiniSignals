"""Tests the working out and the filling in, without CADCraft: python3 test_forms.py [blank ITS1827E.xlsx] [save as.xlsx]
Without the forms, which are not part of Mini Signals, only the working out is tested."""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book
import check_filled
import forms
import gather
from gather import G, M


def model():
    """Four arms: A with its right-turn arrow F, B, and crossing E in one stream; C and D in a second. AM and PM stages differ."""
    m = M.Model(1.0)
    m.add_junction((26, 26))
    m.get("J1")["name"] = "High Street / Mill Lane"
    way = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    def line(d): return [(d[0] * s, d[1] * s) for s in (14, 120)]
    for d, n in zip(way, ("High Street", "Mill Lane", "Station Road", "")):
        m.add_arm(line(d), "in", [3.5], o0=-3.5, name=n)
    for d in way:
        m.add_arm(line(d), "out", [3.65], o0=3.65)
    a = m.kind("arm")
    for n, p in enumerate("ABCD"):
        l = a[n]["lanes"][0]
        l["ph"], l["ar"] = p, "F" if p == "A" else ""
        for t in (1, 2, 3):
            c = m.add_conn("%s.%d" % (a[n]["id"], l["id"]), "%s.1" % a[4 + (n + t) % 4]["id"])
            c["flow"], c["flows"] = 100, {"PM": 80}
    m.add_ped((-6, 11), (6, 11))["ph"] = "E"
    m.kind("ped")[0]["flow"] = 50
    p = G.plan(m.get("J1"))
    ph = "ABCDEF"
    p["ig"] = {x + ">" + y: -1 for x in ph for y in ph if x != y}
    p["ig"].update({z[0] + ">" + z[1]: int(z[2:]) for z in "AB6 BA5 AE7 EA13 BE8 EB13 FB5 BF6 FE6 EF13 CD5 DC6".split()})
    s2 = {"stages": [["C"], ["D"]], "green": [30, 30], "off": 4, "late": []}
    p.update(stages=[["A"], ["A", "F"], ["B"], ["E"]], green=[20, 8, 15, 6], more=[s2], of={"C": 1, "D": 1}, late=[{}, {"A": 3}, {}, {}])
    G.use(m, "PM")
    p.update(stages=[["A"], ["B", "F"], ["E"]], green=[25, 12, 6], late=[{}, {}, {}])
    G.use(m, "AM")
    return m


DRAWING = """scale|1
block|Mpri-F Green|-5|15
block|Mped-Near Side|-7|11
block|Mpbu-Tactile Motor - YES|-7|11
block|Mpbu-Tactile Motor - YES|7|11
block|Mcam-MVD1|3|16
block|Mcont-siemens Large|20|20
head|A|Primary|F Green|Traffic||-5|15|1|
head|F|Primary|RTFA|Traffic|Right turn filter arrow|-5|15|1|1
head|E|Ped|Near Side|Pedestrian||-7|11|1|
head|E|Ped|Near Side|Pedestrian||7|11|2|
head|G2|Primary|F Green|Traffic||60|60|9|
letter|A|-5|16
letter|E|-7|10
ig|A|B|9
loop|AX1|39|Vehicle loop|0.5,53;2.5,53;2.5,55;0.5,55
loop|ASD2|80|Speed loop pair (SA/SD)|0.5,94;2.5,94;2.5,96;0.5,96
loop|?||Vehicle loop|60,-2;62,-2;62,-4;60,-4
loop|BX1|39|Vehicle loop|-1,-53;-3,-53;-3,-55;-1,-55"""


def work_out():
    m = model()
    s = gather.spec(gather.read(DRAWING), m, "J1", title={"PROJECT": "Town centre", "DWGNO": "TS/01", "REV": "B"})
    ph, says = s["phases"], " ".join(t for _, t in s["check"])
    assert list(ph) == list("ABCDEF") and "Phase G2 is left out" in says, list(ph)
    assert [ph[p]["type"] for p in "ABCDEF"] == ["T", "T", "T", "T", "PU", "F"] and ph["F"]["assoc"] == "A", ph
    assert ph["A"]["name"].startswith("High Street") and ph["E"]["name"] == "Peds across High Street", (ph["A"], ph["E"])
    assert ph["E"]["clear"] + ph["E"]["last"] == 13 - 2 and 1 <= ph["E"]["clear"] <= 5
    st = s["stages"]
    assert [x["no"] for x in st] == list(range(9)) and [x["stream"] for x in st] == [1] * 6 + [2] * 3, st
    assert [x["phases"] for x in st] == [[], ["A"], ["A", "F"], ["B"], ["E"], ["B", "F"], [], ["C"], ["D"]]
    assert s["delays"] == [("A", 2, 3, 3)], s["delays"]
    assert [(p["name"], p["stream"]) for p in s["plans"]] == [("AM peak", 1), ("AM peak", 2), ("PM peak", 1), ("PM peak", 2)]
    for p in s["plans"]:
        assert all(0 <= t < p["cycle"] for t, _ in p["moves"])
        assert {n for _, n in p["moves"]} <= {x["no"] for x in st if x["stream"] == p["stream"] and not x["red"]}
    assert s["ig"]["A", "B"] == 6 and "6 s in the traffic model but 9 s" in says and "Loop BX1" in says and "run together in stage 5" in says, says
    assert [d["dem"] for d in s["detectors"] if d["name"] == "Loop with no label"] == ["B"] and any(d["fast"] for d in s["detectors"])
    assert s["site"]["name"] == "Town centre" and s["site"]["drawing"] == "TS/01 Rev B" and s["site"]["make"] == "Siemens (large cabinet)"
    # the same drawing with no model
    n = gather.spec(gather.read(DRAWING))
    assert n["ig"] == {("A", "B"): 9} and not n["plans"] and n["phases"]["E"]["type"] == "PU"
    # and nothing at all
    z = gather.spec(gather.read("scale|1"))
    assert not z["phases"] and not z["stages"] and "area" not in z
    return s, n, z


def fill_in(blank, specs, out=None):
    d = {"customer": "A & B <Council>", "site": "TS 1", "name": 'The "Cross"', "issue": "2", "initials": "XY"}
    for i, s in enumerate(specs):
        b = book.Book(blank)
        assert forms.known(b) == "", forms.known(b)
        r = forms.fill(b, s, d, source="test.dwg")
        with tempfile.TemporaryDirectory() as t:
            f = out if out and not i else os.path.join(t, "f.xlsx")
            b.save(f)
            n, bad = check_filled.check(blank, f)
            assert not bad, bad[:10]
            q = book.Book(f)
            assert q.sheets["Form I"].text("M4") == d["customer"] and q.sheets["Form I"].text("T34") == "2" and q.sheets["Form I"].text("Z34") == "XY"
            assert "already" in forms.known(q)
            print("  forms: %d cells, %d forms, %d things to look at, %d left" % (n, len(r["done"]), len(r["check"]), len(r["left"])))
            if not i:
                v = q.sheets
                assert (v["Form V(a)"].text("D4"), v["Form V(a)"].text("G4")) == ("2", "8")
                assert (v["Form V"].text("R33"), v["Form V"].text("T32"), v["Form V"].text("T33")) == ("0", "2", "6")
                assert [v["Form XI"].text(c + "5") for c in ("D", "H", "K", "N")] == ["A", "2", "3", "3"]
                assert v["Form VIII"].text("D5") == "6" and v["Form VII"].text("C6") == "C" and v["Form XXI(a)"].text("D4") == "PM peak, stream 1"
                assert v["Form XXVII"].text("U30") == "Y" and v["Form XII"].text("L13") == "" and v["Form XII"].text("N13") == "Y", "Form XII"


def choose(blank, s):
    """Sections turned down stay as they came, and those hidden are hidden with their continuation sheets."""
    a = book.Book(blank)
    have = forms.fillable(a, s, {})
    assert {"Form I", "Form III", "Form V", "Form VI", "Form XVIII", "Form XXI"} <= have and "Form XXII" not in have, have
    b, off, hide = book.Book(blank), {"Form V", "Form VI", "Form XVIII"}, {"Admin", "Form XVIII", "Form XXII", "Form XXIII"}
    r = forms.fill(b, s, {"name": "X"}, source="test.dwg", off=off, hide=hide)
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, "f.xlsx")
        b.save(f)
        assert not check_filled.check(blank, f)[1]
        q, a = book.Book(f), book.Book(blank)
        for n, sh in q.sheets.items():
            sh.xml, a.sheets[n].xml
            if forms.section(n) in off | hide:
                assert all(sh.text(c) == a.sheets[n].text(c) for c in sh.cells if "<f" not in sh.cells[c][1]), n
                d = [p for k, p in q.rels(sh.part).values() if k == "drawing"]
                assert all(q.files[p] == a.files[p] for p in d), n
        w = q.read("xl/workbook.xml")
        shut = {m.split('name="')[1].split('"')[0] for m in w.split("<sheet ")[1:] if 'state="hidden"' in m.split(">")[0]}
        assert shut == {n for n in q.sheets if forms.section(n) in hide} and "Form XXIII (b)" in shut and "Form XVIII(h)" in shut, shut
        assert 'activeTab="1"' in w and [n for n, x in q.sheets.items() if 'tabSelected="1"' in x.xml] == ["Form I"]
    assert not {forms.section(k) for k in r["done"]} & (off | hide) and not any("Form VI:" in u or "Form XVIII" in u for u in r["usual"])
    assert ("Form VI", "Not ticked, so left as it came") in r["left"] and "HIDDEN" in forms.report(r, {}, "")
    # spare sheets: nine stages use Form V and V(a), four plans XXI and XXI(a); XVIII(a) is not a continuation
    b = book.Book(blank)
    r = forms.fill(b, s, {}, spare=set(forms.MORE) - {"Form XIV"}, hide={"Form XXXI"})
    shut = {n for n, x in b.sheets.items() if x.hide}
    for n, want in (("Form V", "bc"), ("Form XIII", "abcdefgh"), ("Form XIV", ""), ("Form XVIII", "bcdefgh"), ("Form XXI", "bcdefg")):
        assert {x for x in shut if forms.section(x) == n} == {"%s(%s)" % (n, k) for k in want}, (n, shut)
    assert "Form XXXI" in shut and not any("XXXI" in x for x in r["spare"]) and "(b) to (c)" in forms.report(r, {}, "")
    assert not any(b.sheets[n].put or b.sheets[n].shapes for n in r["spare"])
    b = book.Book(blank)
    forms.fill(b, s, {}, hide=set(forms.SECTIONS))
    try:
        b.save(os.path.join(tempfile.gettempdir(), "never.xlsx"))
    except RuntimeError:
        return
    raise AssertionError("every sheet was hidden")


if __name__ == "__main__":
    specs = work_out()
    print("working out: right")
    if len(sys.argv) > 1:
        fill_in(sys.argv[1], specs, sys.argv[2] if len(sys.argv) > 2 else None)
        choose(sys.argv[1], specs[0])
        assert {forms.section(n) for n in book.Book(sys.argv[1]).sheets} == set(forms.SECTIONS)
        print("filling in: right")
