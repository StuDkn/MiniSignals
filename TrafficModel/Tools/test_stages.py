"""Tests of the stage diagram made from the model: python3 Tools/test_stages.py"""
import copy, math, os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.join(os.path.dirname(os.path.dirname(HERE)), "ControllerForms")]
import gather, make_links, model as M, signals as G, stage_diagram as SD
from make_test import sample


def turned(m, deg):
    """The model turned about the origin."""
    a = math.radians(deg)
    m = copy.deepcopy(m)
    for x in m.items.values():
        for k in ("pts", "via"):
            if x.get(k):
                x[k] = [list(SD.turn(p, a)) for p in x[k]]
        if x.get("pos"):
            x["pos"] = list(SD.turn(x["pos"], a))
    return m


def staged(m, jid):
    n = G.Net(m)
    for i, s in enumerate(G.streams(n.plan(jid))):
        s["stages"] = n.suggest(jid, i)
        s["green"] = [10] * len(s["stages"])
    return m


def check(name, m, jid, clash=0):
    """Every stage has the right symbols in the right place, and Controller Forms reads the same stages back from them."""
    bs, lay = SD.boxes(m, jid, True)
    want = SD.stages([G.Net(v) for _, v in SD.periods(m, jid)], jid)
    assert [b["no"] for b in bs] == [w[0] for w in want] and len(want) > 1, name
    assert lay["clash"] <= clash, (name, lay["clash"])
    d = {"stage": [], "stagetext": []}
    for i, b in enumerate(bs):
        x0 = i * 30.0
        d["stage"].append({"s": "Stage_Block", "p": (x0, 0.0), "k": 1.0, "h": str(i)})
        for k, x, y, a in b["blocks"]:
            for ln in SD.LINES[k]:
                for p in ln:
                    q = M.add((x, y), SD.turn((p[0] * lay["scale"], p[1] * lay["scale"]), math.radians(a)))
                    assert -0.01 <= q[0] <= 30.01 and -0.01 <= q[1] <= 30.01, (name, b["no"], k, q)
                    assert q[0] > 5 or q[1] < 25, (name, "over the number", b["no"], k, q)
            d["stage"].append({"s": k, "p": (x0 + x, y), "k": lay["scale"], "h": "s"})
        d["stagetext"] += [{"s": p, "p": (x0 + x, y)} for p, x, y in b["letters"]]
    got = gather.drawn_stages(d, {str(i): str(b["no"]) for i, b in enumerate(bs)})
    no_at = {b["no"]: i for i, b in enumerate(bs)}
    for (no, _, st), g in zip(want, got):
        assert {q[0] for q in bs[no_at[no]]["letters"]} == set(st), (name, no, "only the phases at green have a letter")
        assert g["no"] == no and g["phases"] == gather.order(gather.letter(p) for p in st), (name, no, sorted(st), g["phases"])
    return bs, lay


low = 1.0
for S in (1.0, 1000.0):
    base = make_links.linked(S)
    for deg in range(0, 360, 15):
        m = turned(base, deg)
        for j in m.kind("junc"):
            low = min(low, check("linked %g turned %d" % (S, deg), m, j["id"])[1]["scale"])
print("two junctions, at 24 angles, in metres and millimetres: right, arrows at %d%% or more" % round(100 * low))

m = staged(sample(), "J1")
check("sample", m, "J1")
m2 = make_links.linked()                                       # a filter arrow, and a crossing in a stream of its own
r = next(r for r, x in G.Net(m2).lanes.items() if x["j"] == "J1" and any(c["gw"] for c in x["out"]) and len(x["out"]) == 1)
m2.lane(r)[1]["ar"] = "F"
p = G.plan(m2.get("J1")); p["sets"] = {}
p["stages"], p["green"], p["late"] = [["A", "B"], ["A", "F"], ["C", "D"], ["E"]], [10] * 4, []
bs, _ = check("filter arrow", m2, "J1")
arrow = [sum(q[0] == "F" for q in b["letters"]) for b in bs]
assert arrow == [0, 0, 1, 0, 0], arrow                         # it is shown only where it runs
assert any(k[0] == "GA4" for k in bs[2]["blocks"])
m3 = make_links.linked()
p = G.plan(m3.get("J1")); G.add_stream(p); G.move_phase(p, "E", 1); staged(m3, "J1")
bs, _ = SD.boxes(m3, "J1", True)
assert {b["stream"] for b in bs} == {0, 1} and all((q[0] == "E") == (b["stream"] == 1) for b in bs for q in b["letters"])
g = SD.grid(bs, 4)
assert [s[1] for s in g] == [b["stream"] for b in bs]          # each stream on a row of its own
print("filter arrow, and a crossing in a stream of its own: right")
# a period that was opened but has no traffic keeps old stages, which are not drawn; with traffic they are, and it is said whose they are
o = make_links.linked(); q = G.plan(o.get("J1")); cs = o.kind("conn")
for c in cs + o.kind("ped"):
    c["flow"], c["flows"] = 100, {}
q["stages"], q["green"], q["late"] = [["A", "B"], ["C", "D"]], [10, 10], []
q["sets"] = {"PM": {"stages": [["A"], ["B"], ["C", "D"]], "green": [10] * 3, "late": [], "off": 0, "more": []}}
shown = lambda m: [sorted(l[0] for l in b["letters"]) for b in SD.boxes(m, "J1")[0]]
assert shown(o) == [["A", "B"], ["C", "D"]] and SD.whose(o, "J1") == [], shown(o)
G.use(o, "PM")                                                 # looking at it makes no difference
assert shown(o) == [["A", "B"], ["C", "D"]], shown(o)
G.use(o, "AM"); cs[0]["flows"]["PM"] = 50
assert shown(o) == [["A", "B"], ["C", "D"], ["A"], ["B"]] and SD.whose(o, "J1") == [("PM peak", [3, 4])], SD.whose(o, "J1")
for c in cs + o.kind("ped"):
    c["flow"], c["flows"] = 0, {}
assert len(shown(o)) == 4, "with no flows at all yet, nothing is left out"
print("periods with no traffic: right")
e = make_links.linked(); q = G.plan(e.get("J1")); q["stages"], q["sets"] = [], {}
assert SD.boxes(e, "J1")[0] == []
assert SD.lisp(*SD.boxes(make_links.linked(), "J1"), 4).count("(") == SD.lisp(*SD.boxes(make_links.linked(), "J1"), 4).count(")")
n = make_links.linked(); n.get("J1")["name"] = 'The "Old"  {Mill}'
assert SD.title(n, "J1") == 'The "Old" {Mill}' and SD.lisp(*SD.boxes(n, "J1"), 4, SD.title(n, "J1")).endswith(r' "The \"Old\" Mill"))')
n.get("J1")["name"] = ""; assert SD.title(n, "J1") == "Junction 1"
for a, l in ((0.5, 1.0), (1.5, 1.0), (1.0, 1.5)):              # other sizes in Settings
    check("sizes %g %g" % (a, l), make_links.linked(), "J1") if SD.boxes(make_links.linked(), "J1", False, a, l)[1]["clash"] == 0 else sys.exit("clash at %g %g" % (a, l))
print("no stages, and other sizes in Settings: right")
