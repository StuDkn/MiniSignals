"""Tests the working out and the filling in, without CADCraft: python3 test_forms.py [blank ITS1827E.xlsx] [save as.xlsx]
Without the forms, which are not part of Mini Signals, only the working out is tested."""
import copy
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book
import check_filled
import forms
import gather
import update
import usual as U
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
    for x in st:                                               # only the phases at green have a letter
        assert sorted({q["s"] for q in x["prims"] if q["t"] == "text"}) == sorted(x["phases"]), x["no"]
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
    d = {"customer": "A & B <Council>", "site": "TS 1", "name": 'The "Cross"', "issue": "2", "initials": "XY", "limit": "5"}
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
            grid = lambda n: {c: q.sheets[n].text(c) for c in q.sheets[n].cells if q.sheets[n].free(c) and book.split(c)[1] < 37 and q.sheets[n].text(c).strip()}
            assert set(grid("Form IX")) == set(grid("Form VIII")) and set(grid("Form IX").values()) <= {"5"} and bool(grid("Form IX")) == bool(s["ig"]), i
            if not i:
                v = q.sheets
                assert (v["Form V(a)"].text("D4"), v["Form V(a)"].text("G4")) == ("2", "8")
                assert (v["Form V"].text("R33"), v["Form V"].text("T32"), v["Form V"].text("T33")) == ("0", "2", "6")
                assert [v["Form XI"].text(c + "5") for c in ("D", "H", "K", "N")] == ["A", "2", "3", "3"]
                assert v["Form VIII"].text("D5") == "6" and v["Form VII"].text("C6") == "C" and v["Form XXI(a)"].text("D4") == "PM peak, stream 1"
                x = v["Form XVIII(a)"]
                assert [(x.text("D%d" % n), x.text("AF%d" % n)) for n in (7, 8, 10, 11)] == [("AX1", "39m FSL"), ("ASD2", "80m FSL"), ("Loop with no label", ""), ("Push buttons, phase E", "2 no.")]
                assert v["Form XXVII"].text("U30") == "Y" and v["Form XII"].text("L13") == "" and v["Form XII"].text("N13") == "Y", "Form XII"


def area(blank):
    """The box picked for the site layout, and the part of the drawing shown, which has the shape of the form's space."""
    from ControllerForms import box, frame
    assert box([]) is None and box([(9, 1), (2, 1), (2, 5), (9, 5)]) == (2, 1, 9, 5)
    for small in ([(0, 0), (0, 0)], [(0, 0), (1, 0.6)]):
        try:
            box(small, 2)
        except RuntimeError:
            continue
        raise AssertionError("a box of no use was taken")
    k = forms.LAYOUT
    assert frame((0, 0, k * 8, 8)) == [[0, 0], [k * 8, 8]] and frame((0, 0, k * 8, 6)) == [[0, -1], [k * 8, 7]]
    (x0, y0), (x1, y1) = frame((0, 0, 8, 10))
    assert (y0, y1) == (0, 10) and abs((x1 - x0) / (y1 - y0) - k) < 1e-9 and abs(x0 + x1 - 8) < 1e-9
    if blank:
        _, _, w, h = book.Book(blank).sheets["Form IV"].box("B4")
        assert abs((w - 6 * book.EMU) / (h - 6 * book.EMU) - k) < 0.001, "the space on Form IV has another shape"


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


def one(blank):
    """One section filled in again: the rest stays, and so does what the designer typed."""
    d, first, second = {"name": "X", "issue": "1", "limit": "5"}, model(), model()
    was = gather.spec(gather.read(DRAWING), first, "J1")
    p = G.plan(second.get("J1"))                               # the model changes: another name, an intergreen, and no crossing arrow stage in AM
    second.kind("arm")[1]["name"] = "New Road"
    p["ig"]["A>B"] = 8
    p["stages"], p["green"], p["late"] = [["A"], ["E"]], [30, 12], [{}, {}]
    now = gather.spec(gather.read(DRAWING), second, "J1")
    assert len(now["stages"]) != len(was["stages"])
    def edit(f, sheet, **cells):                               # as Excel would leave it
        b = book.Book(f)
        b.sheets[sheet].put = cells
        b.save(f)
    with tempfile.TemporaryDirectory() as t:
        f, png = os.path.join(t, "f.xlsx"), os.path.join(os.path.dirname(HERE), "Icons", "%s.png")
        b = book.Book(blank)
        forms.fill(b, was, d, layout=png % "fill", source="a", spare={"Form V", "Form XXI"})
        b.keep(update.record(b, "J1"))
        b.save(f)
        edit(f, "Form VI", W8="9")
        edit(f, "Form VIII", Q20="5")
        edit(f, "Form XIII", O6="X") if book.Book(f).sheets["Form XIII"].free("O6") else None
        assert not check_filled.check(blank, f)[1], check_filled.check(blank, f)[1][:5]
        q = book.Book(f)
        assert q.record()["junction"] == "J1" and forms.known(q, False) == ""
        new = update.differ(q, book.Book(blank), now, d)
        assert new["Form VI"] and new["Form VIII"] and new["Form V"] and new["Form XII"] and not new["Form VII"] and new["Form IV"] is None and not new["Form XVIII"], new
        same = update.differ(q, book.Book(blank), was, d)
        assert {k for k, v in same.items() if v} == {"Form VI"}, same       # changed by hand over what the drawing says
        assert update.differ(book.Book(f), book.Book(blank), was, dict(d, limit="6"))["Form IX"]
        low = forms.fill(book.Book(blank), copy.deepcopy(was), dict(d, limit="6"))["check"]
        assert any("Shorter than the minimum of 6 s" in t and "B to A (5 s)" in t for _, t in low), low
        assert ("Form IX", "Minimum intergreens") in forms.fill(book.Book(blank), copy.deepcopy(was), dict(d, limit=""))["left"]
        for sec in ("Form VI", "Form VIII", "Form V", "Form IV", "Form XII", "Form III", "Form VII", "Form IX"):
            a, b = book.Book(f), book.Book(f)
            r = update.update(b, book.Book(blank), copy.deepcopy(now), d, sec, "J1", png % ("open" if sec == "Form IV" else "fill"), {}, "b")
            b.save(f)
            assert not check_filled.check(blank, f)[1], (sec, check_filled.check(blank, f)[1][:5])
            q = book.Book(f)
            for n, x in q.sheets.items():
                x.xml, a.sheets[n].xml
                if forms.section(n) != sec:                    # nothing else has changed
                    assert x.cells == a.sheets[n].cells and [w[0] for w in q.anchors(x)] == [w[0] for w in a.anchors(a.sheets[n])], (sec, n)
            v = q.sheets
            if sec == "Form VI":                               # what was typed over the drawing's value goes back to it
                want = str(now["phases"]["A"]["min"])
                assert v[sec].text("C9").startswith("New Road") and v[sec].text("W8") == want != "9" and r["changed"] == 2, r
                assert r["replaced"] == ["Form VI W8: %s, was 9" % want] and not r["kept"], r
            if sec == "Form VIII":                             # and what was typed where the drawing has nothing stays
                assert v[sec].text("D5") == "8" and v[sec].text("Q20") == "5", r
            if sec == "Form V":
                k = [w for n in v if forms.section(n) == sec for _, _, w in q.anchors(v[n]) if w.startswith("Stage ")]
                assert len(k) == len(set(k)) == len(now["stages"]) and r["pictures"], k
                assert v["Form V(a)"].text("D4") == "" or len(now["stages"]) > 8
            if sec == "Form IV":
                k = [w for _, _, w in q.anchors(v[sec]) if "Site layout" in w]
                assert len(k) == 1 and r["pictures"] and sum(n.startswith("xl/media/forms") for n in q.files) == 1, k
            if sec == "Form VII":
                assert not r["changed"] and not r["pictures"], r
            r = update.update(book.Book(f), book.Book(blank), copy.deepcopy(now), d, sec, "J1", png % ("open" if sec == "Form IV" else "fill"), {}, "b")
            assert not r["changed"] and not r["replaced"] and not r["foot"] and bool(r["pictures"]) == (sec in ("Form V", "Form IV")), (sec, r)      # and again: only the pictures, as they may have been touched
        # saved again by LibreOffice, which marks cells its own way and loses the pictures' descriptions
        b = book.Book(blank)
        forms.fill(b, was, d, source="a")
        b.keep(update.record(b, "J1"))
        b.save(f)
        b = book.Book(f)
        b.write("xl/styles.xml", b.read("xl/styles.xml").replace('locked="0"', 'locked="false"'))
        for n in [n for n in b.files if n.startswith("xl/drawings/drawing")]:
            b.write(n, re.sub(r' descr="[^"]*"', "", b.read(n)))
        b.save(f)
        b = book.Book(f)
        assert forms.known(b, False) == ""
        update.update(b, book.Book(blank), copy.deepcopy(now), d, "Form V", "J1")
        b.save(f)
        q = book.Book(f)
        assert sum(len(q.anchors(x)) for n, x in q.sheets.items() if forms.section(n) == "Form V") == len(now["stages"])
        # more stages than before: the sheet that was hidden as spare shows
        b = book.Book(blank)
        forms.fill(b, now, d, source="a", spare={"Form V"})
        b.keep(update.record(b, "J1"))
        b.save(f)
        assert len(now["stages"]) <= 8 and "Form V(a)" in shut(book.Book(f))
        b = book.Book(f)
        r = update.update(b, book.Book(blank), copy.deepcopy(was), d, "Form V", "J1")
        b.save(f)
        assert r["shown"] == ["Form V(a)"] and "Form V(a)" not in shut(book.Book(f)) and "Form V(b)" in shut(book.Book(f))
        # a workbook with no record of what was put in it: nothing is taken out, and what may be old is listed
        b = book.Book(blank)
        forms.fill(b, was, d, source="a")
        b.save(f)
        b = book.Book(f)
        assert b.record() is None and update.differ(b, book.Book(blank), now, d)["Form VI"]
        r = update.update(b, book.Book(blank), copy.deepcopy(now), d, "Form XII", "J1")
        b.save(f)
        assert r["changed"] and r["unsure"] and not check_filled.check(blank, f)[1], r
        b = book.Book(f)                                       # now only that section is known; the others are still judged by what they say
        new, same = update.differ(b, book.Book(blank), now, d), update.differ(b, book.Book(blank), was, d)
        assert new["Form VI"] and not new["Form XII"] and not new["Form VII"] and not same["Form VI"] and same["Form XII"], (new, same)
        r = update.update(b, book.Book(blank), copy.deepcopy(now), d, "Form VI", "J1")
        assert r["changed"] == 1 and not r["kept"] and not r["sure"] and len(r["replaced"]) == 1, r
        # every section, in a workbook with no record: the old stage diagrams are replaced, not doubled
        b = book.Book(blank)
        forms.fill(b, was, d, source="a")
        b.save(f)
        assert update.differ(book.Book(f), book.Book(blank), was, d)["Form V"] is None
        for sec in sorted({forms.section(n) for n in forms.fill(book.Book(blank), copy.deepcopy(now), d)["done"]} | {"Form XVIII", "Form XXI"}):
            b = book.Book(f)
            update.update(b, book.Book(blank), copy.deepcopy(now), d, sec, "J1")
            b.save(f)
        q = book.Book(f)
        assert not check_filled.check(blank, f)[1] and sum(len(q.anchors(x)) for n, x in q.sheets.items() if forms.section(n) == "Form V") == len(now["stages"])
        # a section that was left out the first time: its example diagrams go, the logos stay
        b = book.Book(blank)
        forms.fill(b, was, d, source="a", off={"Form V"})
        b.keep(update.record(b, "J1"))
        b.save(f)
        b = book.Book(f)
        update.update(b, book.Book(blank), copy.deepcopy(was), d, "Form V", "J1")
        b.save(f)
        q = book.Book(f)
        assert all(w.startswith("Stage ") for _, _, w in q.anchors(q.sheets["Form V"])) and len(q.anchors(q.sheets["Form V"])) == 8


def council(blank):
    """What a council asks for goes in the right cells, and only where there is something for it to go with."""
    s = gather.spec(gather.read(DRAWING), model(), "J1")
    loops = {"mode": "A", "active": "30", "inactive": "18"}
    u = U.whole({"veh": "7", "ped": "5", "ped_long": "6", "limit": "5", "det": {**{k: dict(loops) for k in ("loop", "stop", "mova", "speed", "above")}, "push": {"active": "10"}, "kerb": {"active": "60", "inactive": "72"}}})
    assert not U.wrong(u) and not U.wrong(U.blank()) and U.sets({"X": {"veh": "9", "odd": 1}})["X"]["veh"] == "9" and "odd" not in U.sets({"X": {"odd": 1}})["X"] and not U.sets({})
    was = U.whole({"times": [["9", "7:30", "AM peak"], ["8", "19:00", "No timing plan"]], "do": ["plan", "max"]})      # as it was first kept
    assert was["times"] == [["9", "07:30:00", "1", "AM peak", ""], ["9", "07:30:00", "2b", "AM peak", ""], ["8", "19:00:00", "0", "", ""]] and U.whole(was) == was and not U.wrong(was)
    assert [U.clock(x) for x in ("7:05", "23.59.59", "24:00", "7am", "07:60:00")] == ["07:05:00", "23:59:59", "24:00", "7am", "07:60:00"]
    assert [x[1] for x in U.in_order([["1", "06:00", "0", "", ""], ["9", "09:00", "0", "", ""], ["9", "7:00", "0", "", ""]])] == ["7:00", "09:00", "06:00"]
    u["first"], u["arrow"] = U.LONGEST, "5"
    u["det"]["push"]["mode"] = "Y"
    u["det"]["loop"].update(make="Make A", ext="1.5", call="0")
    u["times"] = [["9", "07:00:15", "1", "AM peak", ""], ["9", "07:00:15", "2b", "AM peak", ""], ["9", "9:30", "1", "Off peak", ""], ["8", "19:05:00", "0", "", ""], ["1", "08:00:00", "2c", "On", "School sign"],
                  ["6", "10:00:00", "2d", "Out", ""], ["7", "00:00:01", "2e", "To", ""], ["5", "12:00:00", "2a", "Inactive", ""], ["5", "12:00:00", "2", "", "Bleepers off"], ["4", "12:00:00", "1", "7", ""], ["4", "12:00:00", "2b", "Standard", ""]]
    line = lambda *x: {"times": [list(x)]}
    for change, word in (({"veh": "x"}, "Vehicle"), ({"limit": "-4"}, "intergreen limit"), (line("9", "24:00", "0", "", ""), "07:30:00"), (line("9", "08:00", "1", "", ""), "plan"), (line("9", "08:00", "2b", "J", ""), "A to H"), (line("9", "08:00", "2c", "", ""), "switched"), (line("", "08:00", "0", "", ""), "days"), (line("9", "08:00", "", "", ""), "function"),
                         ({"times": u["times"] * 24}, "256"), ({"first": "1.5"}, "Starting"), ({"det": {**u["det"], "above": {"ext": "-1"}}}, "Above ground, extension")):
        assert word in U.wrong({**u, **change}), (change, U.wrong({**u, **change}))
    d = {"name": "X", "issue": "1", "limit": "5", "council": "Sampleshire", "usual": u, "start": {"1": "1", "2": "7"}, "revert": {"1": "4", "2": "3"}}
    assert "Form XIV" in forms.fillable(book.Book(blank), s, d) and "Form XIV" not in forms.fillable(book.Book(blank), s, {**d, "usual": None})
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, "f.xlsx")
        b = book.Book(blank)
        r = forms.fill(b, copy.deepcopy(s), d, source="a")
        b.keep(update.record(b, "J1"))
        b.save(f)
        assert not check_filled.check(blank, f)[1], check_filled.check(blank, f)[1][:5]
        v = book.Book(f).sheets
        def row(n, r_, cs): return [v[n].text(c + str(r_)) for c in cs]
        assert [v["Form V"].text(c) for c in ("R34", "T34", "R35", "T35")] == ["1", "7", "4", ""], "stage 3 is not in stream 2"
        assert [v["Form VI"].text("Y%d" % n) for n in range(8, 15)] == ["7", "7", "7", "7", "6", "5", ""], "the crossing is 12 m"
        assert v["Form VIII"].text("AC40") == "5" and v["Form VIII"].text("AC42") == "10" and v["Form XVII"].text("R8") == ""
        assert [row("Form XVIII", n, ("S", "AA")) for n in (29, 30, 31)] == [["30", "18"], ["10", ""], ["", ""]]
        x = {v["Form XVIII(a)"].text("D%d" % n): row("Form XVIII(a)", n, ("U", "Y", "AA", "AC")) for n in range(7, 14)}
        assert x["AX1"] == ["1.5", "0", "", "A1"] and x["ASD2"] == ["", "", "", "A1"] and x["Push buttons, phase E"] == ["", "", "", "Y2"], x
        makes = {v["Form XVIII"].text("C%d" % n): v["Form XVIII"].text("L%d" % n) for n in range(7, 12)}
        assert makes["Push button unit"] == "" and [m for k, m in makes.items() if k.startswith("Inductive")][0] == "Make A", makes
        clock = [row("Form XIV", n, ("B", "D", "H", "J", "L", "V", "X")) for n in range(6, 17)]
        assert clock == [["1", "9", "7", "0", "15", "1", "1"], ["2", "9", "7", "0", "15", "2b", "A"], ["3", "8", "19", "5", "0", "0", ""], ["4", "1", "8", "0", "0", "2c", "On"], ["5", "6", "10", "0", "0", "2d", "Out"],
                         ["6", "7", "0", "0", "1", "2e", "To"], ["7", "5", "12", "0", "0", "2a", "Inactive"], ["8", "5", "12", "0", "0", "2", ""], ["9", "4", "12", "0", "0", "1", "7"], ["10", "4", "12", "0", "0", "2b", "Standard"], [""] * 7], clock
        assert [v["Form XIV"].text("N%d" % n) for n in (6, 7, 8, 9, 10, 13, 14)] == ["Timing plan, AM peak", "Maximum greens, AM peak", "Isolate controller", "School sign", "Switch phase/stage Out", "Bleepers off", "Timing plan 7"]
        says, left = " ".join(w for _, w in r["check"]), dict.fromkeys(r["left"])
        assert "Off peak: in the timetable" in says and "Reversion stage 3 of stream 2" in says and "Phase F has a minimum green" in says, says
        assert ("Form V", "Reversion stage of stream 2") in left and not any(q[0] == "Form VIII" for q in left) and "Sampleshire" in " ".join(r["usual"])
        # another council, or none: the forms that differ say so, and what the first put in goes
        for c, want in ((u, set()), (None, {"Form VI", "Form VIII", "Form XIV", "Form XVIII"}), ({**u, "veh": "8"}, {"Form VI"})):
            got = update.differ(book.Book(f), book.Book(blank), s, {**d, "usual": c})
            assert {k for k, w in got.items() if w} == want, got
        b = book.Book(f)
        update.update(b, book.Book(blank), copy.deepcopy(s), {**d, "usual": None}, "Form XIV", "J1")
        b.save(f)
        assert book.Book(f).sheets["Form XIV"].text("V6") == ""
    long = {**u, "times": [["8", "%02d:00:00" % (i % 24), "0", "", ""] for i in range(40)]}      # more than one sheet holds
    b = book.Book(blank)
    forms.fill(b, copy.deepcopy(s), {**d, "usual": long}, spare={"Form XIV"})
    assert b.sheets["Form XIV"].put["B37"] == 32 and b.sheets["Form XIV(a)"].put["B13"] == 40 and not b.sheets["Form XIV(a)"].hide and b.sheets["Form XIV(b)"].hide
    many = copy.deepcopy(u)                                    # each kind with fault times of its own, and a whole-phase extension
    many["extend"] = "2"
    b = book.Book(blank)
    r = forms.fill(b, copy.deepcopy(s), {**d, "usual": many})
    assert b.sheets["Form XVII"].put["R8"] == 2 and "R12" not in b.sheets["Form XVII"].put and "overrides" in " ".join(r["usual"])


def shut(b):
    return {m.split('name="')[1].split('"')[0] for m in b.read("xl/workbook.xml").split("<sheet ")[1:] if 'state="hidden"' in m.split(">")[0]}


if __name__ == "__main__":
    area(sys.argv[1] if len(sys.argv) > 1 else None)
    specs = work_out()
    print("working out: right")
    if len(sys.argv) > 1:
        fill_in(sys.argv[1], specs, sys.argv[2] if len(sys.argv) > 2 else None)
        choose(sys.argv[1], specs[0])
        one(sys.argv[1])
        council(sys.argv[1])
        assert {forms.section(n) for n in book.Book(sys.argv[1]).sheets} == set(forms.SECTIONS)
        print("filling in: right")
