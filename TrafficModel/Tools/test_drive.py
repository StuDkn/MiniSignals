"""Checks of the 3D drive: the ground and signals it is given, and that the page moves the traffic as the Animate window
does. The last needs node, and is left out without it.   python3 Tools/test_drive.py"""
import base64, array, json, math, os, random, re, shutil, struct, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.join(os.path.dirname(os.path.dirname(HERE)), "Shared")]
import drive, signs, works, model as M, scene as V, signals as G, sim
from make_test import sample

NONE = {"kerbs": [], "paint": [], "slabs": [], "blocks": [], "letters": []}


def area(t): return sum(abs(M.cross(M.sub(b, a), M.sub(c, a))) / 2 for a, b, c in zip(t[::3], t[1::3], t[2::3]))


def inside(p, t):
    for a, b, c in zip(t[::3], t[1::3], t[2::3]):
        s = [M.cross(M.sub(v, u), M.sub(p, u)) for u, v in ((a, b), (b, c), (c, a))]
        if min(s) >= 0 or max(s) <= 0:
            return True
    return False


def ground():
    L = [(0, 0), (10, 0), (10, 2), (2, 2), (2, 8), (0, 8)]
    assert abs(area(drive.ears(L)) - 32) < 1e-9 and abs(area(drive.ears(L[::-1])) - 32) < 1e-9
    assert not inside((6, 5), drive.ears(L)) and inside((1, 7), drive.ears(L)), "the corner cut out of an L is not filled"
    assert drive.ears([(0, 0), (1, 0)]) == [] and drive.ears([(0, 0), (4, 4), (4, 0), (0, 4)]), "a shape that crosses itself still ends"
    assert abs(area(drive.ribbon([(0, 0), (10, 0)], 0.1)) - 1) < 1e-9
    # a crossroads of 6 m roads that stop 10 m from the middle: road across it, but not over the corners where people stand
    ways = [((10 * x, 10 * y), (x, y), (10 * x - 3 * y, 10 * y + 3 * x), (10 * x + 3 * y, 10 * y - 3 * x)) for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1))]
    mid, corners = drive.middle(ways)
    assert len(corners) == 4 and all(inside(p, drive.ears(mid)) for p in ((0, 0), (9, 2.8), (-2.8, 9), (4, 4))) and not any(inside(p, drive.ears(mid)) for p in ((6, 6), (9, 3.5), (-6, -6))), mid
    # a road 6 m wide with a side road opening in its north kerb, and a model lane only 3 m wide along it
    lane = drive.ribbon([(0, 0), (60, 0)], 3)
    kerbs = [[(0, 3), (27, 3), (27, 9)], [(33, 9), (33, 3), (60, 3)], [(0, -3), (60, -3)], [(10, 1), (12, 1), (12, 1.6), (10, 1.6), (10, 1)]]
    road, paving, strips = drive.inside_kerbs(lane, [[(0, 0), (60, 0)]], kerbs)
    for p, want in (((5, 2.6), 1), ((5, -2.6), 1), ((50, 2.6), 1), ((30, 3.6), 1), ((22, 3.8), 0), ((25.5, 4.2), 0), ((35, 4), 0), ((50, -3.6), 0), ((11, 1.3), 0)):
        assert inside(p, road) == bool(want), (p, "road" if want else "not road")
    # the narrow gap between two lanes is road, and the wide verge between two roads is not
    size = 0.25
    gap = drive.cells(drive.between(drive.covered(drive.ribbon([(0, 0), (40, 0)], 3) + drive.ribbon([(0, 5), (40, 5)], 3) + drive.ribbon([(0, 20), (40, 20)], 3), size), size), size)
    assert inside((20, 2.5), gap) and not inside((20, 12), gap)
    assert [drive.hue(c) for c in ("#ffffff", "#a5a500", "#ff0000", "#00ff00")] == ["grey", "yellow", "red", "other"]


def heads():
    m = sample(); net = G.Net(m); j = "J1"; S = m.S
    a = next(a for a in m.kind("arm") if a["dir"] == "in" and any(l["ph"] for l in a["lanes"]))
    ph = next(l["ph"] for l in a["lanes"] if l["ph"])
    p = M.clean(a["pts"]); out = M.unit(M.sub(p[1], p[0]))                # from the stop line back towards the drivers
    rot = math.atan2(out[1], out[0]) - math.pi / 2                       # a head's symbol points at them
    at = M.add(p[0], M.left(out), 4 * S)
    head = {"name": "Mpri-P- F Green", "p": at, "a": rot, "k": S, "base": "Primary", "state": "P- F Green", "kind": "Traffic", "arrow": ""}
    pole = {"name": "Mpole-Standard Pole", "p": at, "a": 0.0, "k": S}
    clear = lambda p, way: p
    for letters in ([], [(ph, M.add(at, out, 4 * S))], [("Q", M.add(at, out, 4 * S))]):   # with no letter, or one the model lacks: the lane it faces
        hs, poles, arms, cabs, assumed = drive.signals(net, [j], {**NONE, "blocks": [head, pole], "letters": letters}, clear)
        assert len(hs) == 1 and hs[0]["ph"] == ph and abs(drive.turn_of(hs[0]["a"], math.atan2(out[1], out[0]))) < 1e-9 and hs[0]["on"] == at and not assumed, (letters, hs)
    # the letter by the arrow is the arrow's, whichever way round they are drawn
    far = {**head, "state": "S- RTIGA", "base": "Secondary", "arrow": "Right turn indicative arrow"}
    assert drive.letters_for([far], [("K", M.add(at, out, 3 * S)), ("C", M.add(at, out, 4 * S))], 5 * S) == {0: ("C", "K")}
    # a portable signal: drawn by a Street Works layout, or standing on a Temporary Base; any other is as it was
    for more, want in (([], None), ([{"name": "Temporary Base", "p": M.add(at, out, 0.2 * S), "a": 0.0, "k": S}], 1), ([{**pole, "tm": True}], 1), ([{"name": "Temporary Base", "p": M.add(at, out, 9 * S), "a": 0.0, "k": S}], None)):
        h, = drive.signals(net, [j], {**NONE, "blocks": [head, pole] + more}, clear)[0]
        assert h.get("t") == want and h["z"] == drive.HIGH["portable" if want else "post"], (more, h)
        bases = [(b["p"], b["a"]) for b in more if b["name"] == "Temporary Base"]
        got = drive.portables([h], bases, lambda p: p, S)
        assert [q[2] for q in got] == ([1] if want else [0] * len(bases)), got
    # over a mast arm it is higher, and hangs from the arm
    mast = {"name": "Mast Arm-Mast Arm 6m", "p": at, "a": rot, "k": S}
    hs = drive.signals(net, [j], {**NONE, "blocks": [mast, {**head, "p": M.add(at, out, 5 * S)}]}, clear)
    assert hs[0][0]["z"] == drive.HIGH["arm"] and hs[0][0]["on"] is None and abs(M.dist(*hs[2][0]) / S - 6) < 1e-6, hs
    # none drawn: every way in has a near and a far one that face it, and each crossing has two
    hs, poles, _, _, assumed = drive.signals(net, [j], NONE, clear)
    assert assumed == [j]
    for w in drive.approaches(net, [j]):
        want = [l[0] for l in w["lanes"] if l[0]]
        if want:
            got = [h for h in hs if h["k"] == "std" and drive.turn_of(h["a"], w["a"] + math.pi) < 1e-6]
            assert {h["ph"] for h in got} == set(want) or len(set(want)) > 2, (want, got)
            u = (math.cos(w["a"]), math.sin(w["a"]))
            assert min(M.dot(M.sub(h["p"], w["stop"]), u) for h in got) > 0, "they are past the stop line"
    assert sum(h["k"] == "ped" for h in hs) == 2 * sum(bool(w["ph"]) for w in m.kind("ped"))


def urban():
    """Urban 64 poles and cables, push buttons, and a high level head."""
    m = sample(); net = G.Net(m); j = "J1"; S = m.S; clear = lambda p, way: p; every = lambda p: True
    a = next(a for a in m.kind("arm") if a["dir"] == "in"); at = M.add(tuple(a["pts"][0]), (0, 1), 6 * S)
    b = lambda n, p, r=0.0, **k: {"name": n, "p": p, "a": r, "k": S, **k}
    far = lambda x, y: M.add(M.add(at, (1, 0), x * S), (0, 1), y * S)
    head = lambda p: b("Msec-S- F Green", p, base="Secondary", state="S- F Green", kind="Traffic", arrow="")
    ped = b("Mped-Far sided Ped", far(4, 0), base="Pedestrian", state="Far sided Ped", kind="Pedestrian", arrow="")
    d = {**NONE, "blocks": [b("Mpole-Urban 64 Block", at), b("Mcont-Urban 64 Controller", far(-8, 0)), b("Mpole-Standard Pole", far(4, 0)), b("Mcont-Generic Controller", far(-12, 0)),
                            head(at), head(far(0, 1.1)), ped, b("Mpbu-Tactile Motor - NO", far(-3, 0), math.pi)], "cables": [("Power", at, far(-8, 0))]}
    hs, poles, _, cabs, _ = drive.signals(net, [j], d, clear)
    assert [(h["z"], h["p"], h["on"]) for h in hs[:2]] == [(drive.HIGH["post"], at, at), (drive.HIGH["high"], at, at)], ("the one drawn in front is above it", hs)
    assert len(poles) == 2 and [c[0] for c in cabs] == [far(-12, 0)], "the Urban 64 controller has no pole, and a cabinet of its own"
    assert drive.urban(d, every, S) == ([(at, 0.0, False), (far(-8, 0), 0.0, True)], [("Power", at, far(-8, 0), True)]) and drive.urban(d, lambda p: False, S) == ([], []) and drive.urban(NONE, every, S) == ([], [])
    assert drive.urban({**d, "cables": [("Data", far(-8, 0), at), ("Data", at, far(4, 0))]}, every, S)[1] == [("Data", at, far(-8, 0), True), ("Data", at, far(4, 0), False)], "turned to end at the controller"
    assert drive.letter_layers(["0", "MS_PhaseLetter", "MS_Urban64_PhaseLetters", "Letters", "MS_Phase_Table"], ["letters"]) == ["MS_PhaseLetter", "MS_Urban64_PhaseLetters", "Letters"]
    got = drive.buttons(hs, poles, d, every, S)
    assert [(p, own) for p, _, own in got] == [(far(-3, 0), True), (far(4, 0), False)] and drive.turn_of(got[1][1], hs[2]["a"]) > 3.14, ("one drawn on its own, and one for the pedestrian signal, facing the other way", got)
    assert len(drive.buttons(hs, poles, {**d, "blocks": [b("Mpbu-Tactile Motor - NO", far(4.3, 0))]}, every, S)) == 1, "not two on a pole"
    assert abs(drive.HIGH["ped"] - .15 - (drive.HIGH["post"] - .3)) < 1e-9, "the greens are level"


def columns():
    """Lamp columns stand where they are drawn, the same size as their blocks, and hold whatever is fixed to them."""
    import json as J_
    top = os.path.dirname(os.path.dirname(os.path.abspath(drive.__file__)))
    with open(os.path.join(top, "CADCraft", "Blocks", "states.json"), encoding="utf-8") as f:
        kinds = J_.load(f)["Lamp Column"]["states"]
    with open(os.path.join(top, "CADCraft", "MiniSignals.lsp"), encoding="utf-8") as f:
        assert '("Lamp Column" "T_Furniture" %s)' % " ".join('"%s"' % k for k in kinds) in f.read(), "the picker and the command have the same list"
    got = drive.lamps({"blocks": [{"name": "Lamp Column-" + k, "p": (9.0 * i, 0.0), "a": 0.0, "k": 1.0} for i, k in enumerate(kinds)]}, lambda p: p[0] < 1e6)
    assert len(got) == len(kinds) and all(os.path.exists(os.path.join(top, "CADCraft", "Blocks", "T_Furniture", "Lamp Column-%s.dwg" % k)) for k in kinds)
    for (p, a, kind, high, arm), k in zip(got, kinds):
        assert k.lower() == "%dm %s" % (high, kind) and abs(a - math.pi / 2) < 1e-9 and (arm > 0.5) == kind.endswith("arm"), k
    assert signs.NOT_SIGNS.search("Lamp Column-6m Single Arm"), "a lamp column is not a sign"
    m = sample(); net = G.Net(m); j = "J1"; S = m.S
    at = M.add(M.clean(next(a for a in m.kind("arm") if a["dir"] == "in")["pts"])[0], (0, 1), 4 * S)
    head = {"name": "Mpri-P- F Green", "p": at, "a": 0.0, "k": S, "base": "Primary", "state": "P- F Green", "kind": "Traffic", "arrow": ""}
    lamp = {"name": "Lamp Column-8m Single Arm", "p": at, "a": 0.0, "k": S}
    hs, poles, _, _, _ = drive.signals(net, [j], {**NONE, "blocks": [lamp, head]}, lambda p, way: p)
    assert hs[0]["on"] == at and poles == [], "a head on a lamp column needs no pole of its own"
    hs, poles, _, _, _ = drive.signals(net, [j], {**NONE, "blocks": [{**lamp, "p": M.add(at, (1, 0), 3 * S)}, head]}, lambda p, way: p)
    assert poles == [at], "but one near to a column does"


def footpaths():
    """Paving is as high as the kerbs, comes down at a crossing and where there is no kerb, and the railing stands on it."""
    m = sample(); net = G.Net(m); plan = net.plan("J1"); plan["stages"] = net.suggest("J1"); plan["green"] = net.least("J1")
    net = G.Net(m); js = sim.group(net, "J1"); S = m.S; g = sim.Sim(m, "J1", 5, 1).run()
    w = m.kind("ped")[0]; a, b = w["pts"][0], w["pts"][-1]; L = M.dist(a, b) / S; u = M.unit(M.sub(b, a)); n = M.left(u)
    at = lambda x, y: M.add(M.add(a, u, x * S), n, y * S)        # metres along the crossing and to its left
    kerbs = [[at(x, y) for y in range(-20, 21, 4)] for x in (0, L)]
    rail = {"name": "Railing-2m", "p": at(-0.5, 6), "a": math.atan2(n[1], n[0]) - math.pi / 2, "k": S, "layer": "0"}
    yellow = ("line", [at(0.2, y) for y in (-15, 15)], "#ffff00", 0.1 * S)
    away = 1 if at(0, 15)[0] < at(0, -15)[0] else -1                # the way there is no side road
    rail["p"] = at(-0.5, 6 * away)
    d = drive.scene(net, js, g, {**NONE, "kerbs": kerbs, "blocks": [rail], "paint": [yellow]}, "t")
    o = V.scene(net, js)["box"]; o = ((o[0] + o[2]) / 2, (o[1] + o[3]) / 2); own = lambda p: ((p[0] - o[0]) / S, (p[1] - o[1]) / S)
    for q, x in zip(d["kerbs"], (0, L)):
        for p in q:
            y = M.dot(M.sub(p, own(at(x, 0))), n) * away
            if abs(y) < w["w"] / 2 - 0.2:
                assert p[2] < 0.02, ("down across the crossing", y, p)
            elif w["w"] / 2 + 1.3 < y < 15:
                assert p[2] == drive.UPSTAND, ("up beside it", y, p)
        hs = [(M.dist(p[:2], r[:2]), abs(p[2] - r[2])) for p, r in zip(q, q[1:])]
        assert all(rise <= 0.13 * far + 0.002 for far, rise in hs), "no steps in a kerb"
    (e, f), = d["rails"]
    assert abs(M.dist(e[:2], f[:2]) - 2.1) < 0.01 and e[2] == f[2] == drive.UPSTAND and M.dist(e[:2], own(at(-0.5, 6 * away + 0.05))) < 0.01, (e, f)
    assert any(c == "#e8bd2e" for c, _ in d["ground"]) and not any(c == "#e8bd2e" for c, _ in d["raised"]), "a yellow line by the kerb stays on the road"
    size, _, b64 = d["slopes"]; s = array.array("h"); s.frombytes(base64.b64decode(b64)); assert len(s) % 8 == 0 and min(s[4::8]) >= 0
    def high(p):
        x, y = p[0] / size, p[1] / size
        return next((max(s[i + 4:i + 8]) / 2000 for i in range(0, len(s), 8) if s[i] <= x < s[i + 1] and s[i + 2] <= y < s[i + 3]), 0)
    assert all(high(own(at(x, y))) == drive.UPSTAND for x in (-0.9, -1.3, L + 0.9, L + 1.3) for y in (7 * away, 5.3 * away)) and high(own(at(-0.6, 0))) < 0.08 and high(own(at(L / 2, 5))) == 0
    drop = [at(x, y * away) for x, y in ((0, 12), (0, 14), (-0.125, 14), (-0.125, 12), (0, 12))]
    d_ = drive.scene(net, js, g, {**NONE, "kerbs": kerbs, "drops": [drop]}, "t")
    hs = {round(M.dot(M.sub(p, own(at(0, 0))), n) * away, 1): p[2] for p in d_["kerbs"][0]}
    assert all(z < 0.02 for y, z in hs.items() if 12 <= y <= 14) and all(z == drive.UPSTAND for y, z in hs.items() if 5 < y < 10.8 or 15.3 < y < 17), "a dropped kerb that is drawn"
    bare = drive.scene(net, js, g, {**NONE, "blocks": [rail]}, "t")
    assert not bare["raised"] and not bare["slopes"] and not bare["steps"] and bare["rails"][0][0][2] == 0, "no kerbs drawn: all is flat, as it was"
    if shutil.which("node"):
        q = d["walks"][w["id"]]; ps = [[q[0][0] + u[0] * x, q[0][1] + u[1] * x] for x in (-1.6, -0.3, 1, L / 2, L - 1, L + 1.6)]
        got = node(drive.page(d), "return [%s.map(p=>rise(p,%s)),paving(D.slopes).length]" % (json.dumps(ps), json.dumps(w["id"])))
        assert got[0][0] > 0.05 and got[0][1] < 0.05 and got[0][2:5] == [0, 0, 0] and got[0][5] > 0.05 and got[1] == len(s) // 8 * 60, got


def vehicles():
    with open(os.path.join(os.path.dirname(HERE), "vehicles.json"), encoding="utf-8") as f:
        d = json.load(f)
    page = open(os.path.join(os.path.dirname(HERE), "drive.html"), encoding="utf-8").read()
    used = json.loads(re.sub(r"(\w+):", r'"\1":', re.search(r"const MODEL = (.*?);", page)[1]))
    assert set(d) == {k for ks in used.values() for k in ks} | {"cab", "trailer"} and set(used) | {"hgv"} == set(sim.KINDS)
    size = {k: sim.KINDS[kind][:2] for kind, ks in used.items() for k in ks}; size.update(cab=(5.8, 2.5), trailer=(13.5, 2.55))
    for k, v in d.items():                                       # near enough as long and wide as the traffic takes them to be
        raw = base64.b64decode(v["body"]["v"]); p = [struct.unpack_from("<hhhbbbB", raw, i) for i in range(0, len(raw), 10)]
        x, y, z = (([q[n] / 1000 for q in p]) for n in range(3)); long, wide = size[k]
        assert -0.03 < max(x) < 0.05 and abs(min(x) + v["len"]) < 0.08 and abs(max(z) - v["high"]) < 0.01 and min(z) > 0, k
        assert abs(v["len"] - long) < (0.45 if long == 4.4 else 0.01) and wide * 0.9 < max(y) - min(y) < wide * 1.35, (k, "mirrors stick out")
        assert len(v["wheels"]) == (6 if k == "trailer" else 4) and all(w[1] * w[2] > 0 and abs(w[1]) < wide / 2 and -v["len"] < w[0] < 0 for w in v["wheels"]), k
        order = struct.unpack("<%dH" % (len(base64.b64decode(v["body"]["i"])) // 2), base64.b64decode(v["body"]["i"]))
        assert max(order) < len(p) and max(q[6] for q in p) < len(v["body"]["c"]) and len(order) % 3 == 0
        yellow = [p[i][0] / 1000 for i in order if v["body"]["c"][p[i][6]] == [246, 200, 20]]
        assert ("tail" in v["body"]["c"] and min(yellow) < -v["len"] + 0.6) if k != "cab" else True, (k, "a yellow plate and red lamps at the back")
    assert "CC BY 4.0" in page and "3dcity.live" in page and "vinish.dev" in page, "their makers are named, as the licence asks"


def smooth():
    """A right angle turned at walking pace and at speed: the way a vehicle points must change evenly, on the line it was given."""
    S, r = 1000.0, 8.0; pts = [(0, 0), (30 * S, 0)] + [(30 * S + r * S * math.sin(a), r * S - r * S * math.cos(a)) for a in (0.3, 0.6, 0.9, 1.2, math.pi / 2)] + [(38 * S, 40 * S)]
    t = sim.Track(pts, 10.0, S); raw = [0.0]
    for a, b in zip(pts, pts[1:]):
        raw.append(raw[-1] + math.dist(a, b) / S)
    for kind, most in (("car", 2.5), ("van", 2.5), ("bus", 2.5), ("hgv", 4)):
        way, step = [], 0.05
        for i in range(int((raw[-1] - 24) / step)):
            q = t.bodies(12 - 10 + i * step, kind)[0]; way.append(math.degrees(math.atan2(q[2][1], q[2][0])))
        rate = [(b - a) / step for a, b in zip(way, way[1:])]
        assert max(abs(b - a) for a, b in zip(rate, rate[1:])) < most * step * 10 and min(rate) > -0.3 and 85 < way[-1] - way[0] < 95, (kind, max(abs(b - a) for a, b in zip(rate, rate[1:])))
    for s in range(0, int(raw[-1]), 1):                          # no more than a hand or two off the line, and nowhere off it along the straights
        q = t.point(s - 10.0); i = min(max(next((n for n, v in enumerate(raw) if v > s), 1) - 1, 0), len(pts) - 2); k = (s - raw[i]) / (raw[i + 1] - raw[i])
        off = math.dist(q, [pts[i][n] + (pts[i + 1][n] - pts[i][n]) * k for n in (0, 1)]) / S
        assert off < (0.001 if s < 23 else 0.5), (s, off)


def node(page, code):
    """What some JavaScript gives, run with the page's own sums (all of it before the shapes)."""
    s = page[page.index("<script>") + 8:page.index("// ---- shapes")].replace("const $ = i => document.getElementById(i), ", "const ")
    with tempfile.TemporaryDirectory() as f:
        q = os.path.join(f, "page.js")
        with open(q, "w", encoding="utf-8") as h:
            h.write(s + "\nconsole.log(JSON.stringify((() => {%s})()))" % code)
        return json.loads(subprocess.run([shutil.which("node"), q], capture_output=True, text=True, encoding="utf-8", check=True).stdout)


def boards():
    """The drawing's signs: their faces, sizes, which way they face, and plates that share a post."""
    def e(kind, **c): return kind, [(0, kind)] + [(int(k[1:]), v) for k, v in c.items()]
    def poly(x0, y0, x1, y1): return [(10, "%f,%f" % p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    def hatch(colour, style, *loops): return "HATCH", [(0, "HATCH"), (62, colour), (70, "1"), (75, style)] + [q for b in loops for q in [(92, "3")] + poly(*b) + [(97, "0")]]
    base = (0.0, 0.0)
    red = hatch("1", "1", (-1, 0, 1, 2), (-.8, .2, .8, 1.8), (-.2, .8, .2, 1.2))
    defs = {"No Entry": (base, [red, e("TEXT", _1="GO", _10="0,0", _11="0.000000,1.000000", _40="0.3", _62="250", _72="1", _73="2", _7="MS_Sign")]),
            "Plate": (base, [hatch("2", "0", (-1, 0, 1, .5)), e("ATTDEF", _1="400 yds", _2="DISTANCE", _10="0,.1", _40="0.2", _62="250", _70="0")]),
            "PRS": (base, [e("CIRCLE", _10="0,0", _40="1")]), "Both": ((1.0, 1.0), [("INSERT", [(2, "No Entry"), (10, "1,3"), (41, "2"), (42, "2"), (50, "0")])])}
    f = signs.face("No Entry", defs)
    assert f["b"] == [-1, 0, 1, 2] and len(f["o"][0][2]) == 2 and f["o"][0][1] == "#ff0000", ("what is inside the hole is left out", f)
    assert f["o"][1] == ["t", "#333333", 0.0, 1.0, 0.3, "GO", 1, 2, 0.0, 1], f["o"][1]
    assert signs.face("Plate", defs)["o"][1][5] == "400 yds" and signs.face("Plate", defs, {"DISTANCE": "1 mile"})["o"][1][5] == "1 mile"
    assert signs.face("PRS", defs) is None and signs.face("Both", defs)["b"] == [-2, 2, 2, 6], "a symbol has no face, and a block inside another is put in its place"
    s = lambda n, x, y, a=0.0, tab="T_Signs", k=1.0: {"name": n, "tab": tab, "p": (x, y), "a": a, "k": k, "face": signs.face("No Entry" if n != "Plate" else n, defs)}
    assert signs.size(s("Ford", 0, 0), 1) == .375 and signs.size(s("MS-Map-1", 0, 0, tab="built"), 1) == 1 and signs.size({**s("x", 0, 0, tab=""), "k": 40.0}, 1) == .375
    lanes = [[(-50, 0), (50, 0)], [(50, 4), (-50, 4)]]           # one way each, driving on the left would have them the other way about
    way = lambda *a: round(math.degrees(signs.facing(*a, lanes, 1.0)[1])) % 360
    assert way((0, -3), 0, False) == 0 and way((0, 7), 0, False) == 180 and way((0, -3), 0, True) == 180, "the nearest lane's traffic; no entry faces those who may not"
    assert way((0, 2), math.pi / 2, False) == 180 and way((0, 2), -math.pi / 2, False) == 0, "between the two, the way it was turned"
    here = [s("Ford", 0, 9), s("Plate", 0, 8.5), s("Ford", 20, 9), s("Ford", 0, 90), {**s("PRS", 40, 9, tab=""), "face": None}, s("Ford", 10, 5)]
    faces, out = signs.place(here, lanes, 1.0, [(20, 9)], lambda p, u: (p[0], max(p[1], 6.5)))
    assert len(out) == 4 and [len(o["f"]) for o in out] == [2, 1, 1, 1] and len(faces) == 5, ("one is too far off", out)
    a, b = out[0]["f"]
    assert a[1] == 2.1 and abs(b[1] - (2.1 + .5 * .375 + .03)) < .001 and faces[a[0]]["b"][3] == .5, ("the plate is below", a, b)
    assert out[1]["post"] == [] and out[1]["shared"] and [o["kind"] for o in out] == ["sign", "sign", "sign", "blank"] and out[2]["p"] == (10, 6.5), out
    assert signs.BUILT.match("MS-Map-85143563") and not signs.BUILT.match("MS-C78AFD691")
    for n, want in {"MS_Signs": 1, "ROAD_SIGN": 1, "ROAD_SIGN_ID": 0, "MS_Signals": 0, "DESIGN": 0, "Signs General": 1}.items():
        assert bool(signs.LAYER.search(n) and not signs.NOT_LAYER.search(n)) == bool(want), n
    # box signs: their words from the file CADCraft writes, leaving out those of the blocks it holds, and their places by the head
    dxf = lambda *p: "\n".join("%3d\n%s" % q for q in p)
    one = lambda n, **t: [(0, "INSERT"), (66, 1), (2, n)] + [q for k, v in t.items() for q in ((0, "ATTRIB"), (1, v), (2, "POSITION" + k))] + [(0, "SEQEND")]
    text = dxf((0, "SECTION"), (2, "BLOCKS"), *one("MiniSigsBoxSignNew-TL", TL="1"), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES"), (0, "INSERT"), (2, "Mpri-P- F Green"),
               *one("MiniSigsBoxSignNew-BL TR", BL="NRT", TR="EXCEPT TAXIS"), *one("Pole_Number", X="7"), *one("MiniSigsBoxSignNew-TL", TL="BO"), (0, "ENDSEC"))
    assert signs.dxf_words(text) == [{"POSITIONBL": "NRT", "POSITIONTR": "EXCEPT TAXIS"}, {"POSITIONTL": "BO"}], signs.dxf_words(text)
    head = {"k": "std", "p": (0, 0), "a": math.pi, "z": 3.0, "on": (0, 0), "x": "right"}
    sign = {"name": "MiniSigsBoxSignNew-BL TR", "tab": "box", "p": (0, 0), "a": math.pi / 2, "k": 1.0, "face": None, "words": {"BL": "NRT", "TR": "EXCEPT TAXIS"}}
    faces = []; low, top = signs.boxes([sign, {**sign, "p": (9, 9)}, {**sign, "a": 0.0}], [head], 1.0, faces)
    assert len(faces) == 2 and low["p"][1] > 0 > top["p"][1] and abs(top["p"][1] + low["p"][1]) < 1e-9, ("the driver goes east: left is north", low, top)
    assert abs(signs.boxes([{**sign, "words": {"BR": "BO"}}], [{**head, "plates": []}], 1.0, [])[0]["p"][1] + .66) < 1e-9, "a low one is outside the green arrow"
    assert low["f"][0][1] == 2.7 and top["f"][0][1] == 3.04 and low["a"] == math.pi and head["plates"] == [[-.35, -.3], [.35, .04]] and signs.place([sign], lanes, 1.0, [], lambda p, u: p) == ([], [])
    for c in ("NUT", "NLT", "NRT", "BO", "AHO", "TL", "TR", "EXB", "BUSES ONLY", "6-9AM"):
        assert signs.plate(c)["b"] == [-1, -1, 1, 1] and all(o[0] in "flt" for o in signs.plate(c)["o"])
    assert [o[5] for o in signs.plate("EXB")["o"] if o[0] == "t"] == ["Except", "buses"]
    mine = signs.tabs()
    assert len(mine) > 400 and mine["no entry"] == "T_Signs" and "cone" not in mine and not any(n.startswith("railing") for n in mine)


def sight(d):
    """A straight road from the west to a stop line at 0,0, with a primary on the left and a secondary over the junction."""
    head = lambda x, y, b: {"k": "std", "p": [x, y], "a": math.pi, "z": 3.0, "j": 0, "ph": "A", "ar": "", "on": [x, y], "g": "full", "x": "", "b": b}
    way = {"arm": "West", "lane": "1/1", "j": 0, "ph": "A", "ar": "", "p": [[-100, 0], [-30, 0], [0, 0]]}
    def look(walls, heads=(head(2.5, 2.5, "P"), head(20, -3, "S")), mph=30, more=""):
        p = drive.page({**d, "ways": [way], "heads": list(heads), "walls": walls, "routes": [], "cars": []})
        return node(p, more + "const c=check(D.ways[0],%d,'car');return {i:c.items.map(q=>[q[0],q[2]]),w:c.items.map(q=>q[1]),h:c.heads.map(h=>[h.name,h.clear,h.first||0,h.off])}" % mph)
    a = look([])
    assert [q[0] for q in a["i"]] == [1] * 5 and [h[:2] for h in a["h"]] == [["Primary", 100], ["Secondary", 100]], a
    assert abs(a["h"][1][3] - math.degrees(math.atan2(2.6, 21.9))) < 0.01, "from the driver's eye, 1.9 m back and 0.4 m to the right"
    # a wall 2 m high beside the road at 40 m: it hides the primary while the line to its green (2.7 m up, 0.33 m out) goes through it below its top
    hid = []
    for k in range(41, 101):
        u = (k - 40) / (k + 2.5 - 0.33)
        if -0.4 + 2.9 * u >= 0.5 and 1.05 + 1.65 * u < 2:
            hid.append(k)
    a = look([["WALL", 2.0, "#999999", [[[-40, 0.5], [-40, 10]]]]])
    assert a["h"][0][1] == hid[0] - 1 and a["h"][0][2] == (100 if 100 not in hid else hid[0] - 1), (a["h"], hid[0], hid[-1])
    assert a["i"][1][0] == 0 and "WALL hides it" in a["w"][1] and a["h"][1][1] == 100, a
    assert look([["WALL", 0, "#999999", [[[-40, 0.5], [-40, 10]]]]])["i"][1][0] == 1, "a height of 0 leaves it out"
    assert look([["B", 6, "#999999", [[[-40, 0.5], [-40, 10]]]]], more="RISE.car[2]=2.4;")["i"][1][0] == 0, "nor does a higher eye see over a building"
    big = lambda z: {"faces": [{"b": [-1.0, 0, 1.0, 1.0], "o": []}], "signs": [{"p": [-20, 1.5], "a": math.pi, "f": [[0, z, 1.0]], "post": [0], "kind": "sign", "shared": False}]}
    d.update(big(1.4)); a = look([])
    assert a["i"][1][0] == 0 and "a sign hides it" in a["w"][1], a["w"]
    d.update(big(9)); assert look([])["i"][1][0] == 1, "a sign hides nothing below it"
    d.update({"faces": [], "signs": []})
    a = look([["B", 6, "#999999", [[[10, -9], [10, 9]]]]])                   # across the junction: nothing in view when waiting
    assert [q[0] for q in a["i"]][3] == 0 and "no head is in view" in a["w"][3], a
    a = look([], [head(1.0, 2.5, "P")], 40)                                  # one head only, and too near the stop line
    assert a["i"][0][0] == 0 and a["i"][1][0] == 1 and any("1.0 m past the stop line" in w for w in a["w"]), a
    a = look([], [head(2.5, 2.5, "P"), head(60, -40, "S")])
    assert "34° off the line of sight" in " ".join(a["w"]) or "33° off" in " ".join(a["w"]), a["w"]
    # what vehicles hide: a trailer does, a car does not hide what is high above it, and nothing does from behind you or beside
    p = drive.page({**d, "ways": [], "heads": [], "walls": [], "routes": [], "cars": []})
    box = lambda x, y, long, half, high: [x, y, 0, 0, long, half, high, {"kind": "hgv"}]
    ask = [([30, 0, 2.7], box(20, 0, 13.5, 1.27, 4.0), 1), ([30, 0, 2.7], box(20, 3, 13.5, 1.27, 4.0), 0), ([30, 0, 5.8], box(10, 0, 4.4, 0.9, 1.48), 0),
           ([30, 0, 2.7], box(-2, 0, 13.5, 1.27, 4.0), 0), ([30, 0, 2.7], box(50, 0, 13.5, 1.27, 4.0), 0), ([30, 0, 1.3], box(10, 0, 4.4, 0.9, 1.48), 1)]
    got = node(p, "return %s.map(([t,b])=>vehicleHiding([0,0,1.05],t,[b])?1:0)" % json.dumps([a[:2] for a in ask]))
    assert got == [a[2] for a in ask], got


def boxes(b, at=0, end=None):
    """The boxes of an MP4 file, by path, with where their insides start and end."""
    out, end = {}, len(b) if end is None else end
    while at < end:
        n, name = struct.unpack(">I", b[at:at + 4])[0], b[at + 4:at + 8].decode("latin-1"); head = 8
        if n == 1:
            n, head = struct.unpack(">Q", b[at + 8:at + 16])[0], 16
        assert n >= head and at + n <= end, (name, n)
        out[name] = (at + head, at + n)
        inside = {"moov": 0, "trak": 0, "mdia": 0, "minf": 0, "stbl": 0, "stsd": 8, "avc1": 78, "vp09": 78}.get(name)
        if inside is not None:
            out.update({name + "/" + k: v for k, v in boxes(b, at + head + inside, at + n).items()})
        at += n
    return out


def film(d):
    """The video file the page writes: its boxes fill it exactly, and point at the pictures."""
    p = drive.page(d)
    for codec, order in (("avc1.640028", [0, 1, 2, 3, 4]), ("vp09.00.40.08", [0, 1, 2, 3, 4]), ("avc1.4d0028", [0, 2, 1, 4, 3])):
        got = node(p, "const pics=%s.map((at,i)=>({data:new Uint8Array(100+i).fill(i+1),size:100+i,key:i===0||i===3,at}));"
                      "const f=mp4({w:1920,h:1080,fps:30,codec:'%s',setup:new Uint8Array([1,2,3]),colour:[1,1,1,false],pics});return f.map(x=>[...x]).flat()" % (order, codec))
        b = bytes(got); x = boxes(b); st = "moov/trak/mdia/minf/stbl/"
        word = lambda name, i, n=1: struct.unpack_from(">%dI" % n, b, x[st + name][0] + 4 + 4 * i)
        assert list(x)[:2] == ["ftyp", "moov"] and st + "stsd/" + codec[:4] + "/" + ("avcC" if codec[0] == "a" else "vpcC") in x
        assert word("stts", 0, 3) == (1, 5, 1) and word("stsz", 0, 7) == (0, 5, 100, 101, 102, 103, 104) and word("stss", 0, 3) == (2, 1, 4)
        assert word("co64", 1, 2) == (0, x["mdat"][0]) and b[x["mdat"][0]:x["mdat"][1]] == b"".join(bytes([i + 1]) * (100 + i) for i in range(5)) and x["mdat"][1] == len(b)
        if order[1] == 2:                                        # pictures that are not in the order they are shown
            late = struct.unpack_from(">10i", b, x[st + "ctts"][0] + 8)
            assert [i + late[2 * i + 1] for i in range(5)] == order
        else:
            assert st + "ctts" not in x


def opened():
    """The temporary page: in a folder of its own, old ones cleared away, and given to the default browser."""
    keep = tempfile.tempdir, os.environ["PATH"], drive.browser, drive.webbrowser.open
    with tempfile.TemporaryDirectory() as f:
        try:
            tempfile.tempdir = f
            drive.browser = lambda: ""
            old, new, other = (os.path.join(f, n) for n in ("minisignals_drive_old", "minisignals_drive_new", "something_else"))
            for q in (old, new, other):
                os.mkdir(q)
            for q in (old, other):
                os.utime(q, (1, 1))
            p = drive.temporary("a page \u2713")
            assert open(p, encoding="utf-8").read() == "a page \u2713" and p.endswith("drive.html") and os.path.dirname(os.path.dirname(p)) == f
            assert not os.path.exists(old) and os.path.exists(new) and os.path.exists(other), "only our own old ones go"
            asked = []; drive.webbrowser.open = lambda u: asked.append(u) or True
            assert drive.browse(os.path.join(f, "a b.html")) and asked[0].startswith("file:///") and asked[0].endswith("/a%20b.html")
            if os.name != "nt":
                tool, said = os.path.join(f, "gtk-launch"), os.path.join(f, "said")
                with open(tool, "w") as h:
                    h.write('#!/bin/sh\necho "$@" > "%s"\n' % said)
                os.chmod(tool, 0o755); os.environ["PATH"] = f + os.pathsep + keep[1]; drive.browser = lambda: "some.Browser.desktop"
                assert drive.browse(p) and open(said).read().split() == ["some.Browser.desktop", drive.pathlib.Path(p).as_uri()] and len(asked) == 1
                with open(tool, "w") as h:
                    h.write("#!/bin/sh\nexit 1\n")
                assert drive.browse(p) and len(asked) == 2, "if that fails, whatever else opens web pages"
        finally:
            tempfile.tempdir, os.environ["PATH"], drive.browser, drive.webbrowser.open = keep


def pages():
    m = sample(); net = G.Net(m); plan = net.plan("J1")
    plan["stages"] = net.suggest("J1"); plan["green"] = net.least("J1")
    an = m.get("J1").setdefault("anim", {}); an["mix"] = {"van": 10, "bus": 5, "hgv": 10}
    net = G.Net(m); js = sim.group(net, "J1"); g = sim.Sim(m, "J1", 5, 1).run()
    g = json.loads(json.dumps(g))
    d = drive.scene(net, js, g, NONE, "A </script> & <b>")
    p = drive.page(d)
    assert p.count("</script>") == 1 and "/*DATA*/null" not in p and "http" not in re.sub(r'const D = .*', "", p), "one file that asks for nothing from elsewhere"
    # a misspelt WebGL name is no error to the browser, which just leaves the picture out: blank signs, once
    known = set("""ARRAY_BUFFER BLEND CLAMP_TO_EDGE COLOR_BUFFER_BIT COMPILE_STATUS CULL_FACE DEPTH_BUFFER_BIT DEPTH_TEST FLOAT FRAGMENT_SHADER LINEAR
        LINEAR_MIPMAP_LINEAR LINES LINK_STATUS ONE ONE_MINUS_SRC_ALPHA POLYGON_OFFSET_FILL RGBA SRC_ALPHA STATIC_DRAW DYNAMIC_DRAW TEXTURE_2D TEXTURE_MAG_FILTER TEXTURE_MIN_FILTER
        TEXTURE_WRAP_S TEXTURE_WRAP_T TRIANGLES UNPACK_PREMULTIPLY_ALPHA_WEBGL UNSIGNED_BYTE VERTEX_SHADER""".split())
    with open(os.path.join(os.path.dirname(drive.__file__), "drive.html"), encoding="utf-8") as f:
        odd = set(re.findall(r"\bgl\.([A-Z]\w*)", f.read())) - known
    assert not odd, ("not WebGL names, or new ones to add here", odd)
    if shutil.which("node"):                                     # all of the page's script is good, not only the sums that are run below
        with tempfile.TemporaryDirectory() as f:
            q = os.path.join(f, "page.js")
            with open(q, "w", encoding="utf-8") as h:
                h.write(p[p.index("<script>") + 8:p.rindex("</script>")])
            r = subprocess.run([shutil.which("node"), "--check", q], capture_output=True, text=True, encoding="utf-8")
            assert not r.returncode, r.stderr
    # turning vehicles indicate, the right way, from before the stop line until they are round; those going ahead do not
    turns = {t: [m.turn(net.conns[i]["c"]) for i in t.split(">")] for t in g["routes"]}
    assert {"L", "A", "R"} <= {w for q in turns.values() for w in q}
    for t, q in turns.items():
        got = g["routes"][t]["turns"]
        assert [x[0] for x in got] == [1 if w == "L" else -1 for w in q if w != "A"] and all(a < b for _, a, b in got), (t, q, got)
        assert q[0] == "A" or got[0][1] == -M.INDICATE and got[0][2] > 5
    names = {"BUILDING_LINE": 6.0, "BUILDING_TEXT": None, "WALL": 2.0, "WALL_ID": None, "Hedge": 2.0, "KERB": None, "RAILINGS": None}
    for n, high in names.items():
        k = next((k for k in drive.BLOCKS if k[0] in n.upper()), None)
        assert (k[1] if k and not drive.NOT_BLOCKS.search(n) else None) == high, n
    assert len(d["ways"]) == sum(bool(l["ph"]) and l.get("sig", True) for a in m.kind("arm") if a["dir"] == "in" for l in a["lanes"]) and all(-1 <= i < len(d["ways"]) for r in d["routes"] for i in r["w"])
    for w in d["ways"]:                                          # the last point is the stop line: a route from that lane goes through it
        assert math.dist(w["p"][0], w["p"][-1]) > 20
    tops = re.findall(r"^(?:async )?(?:function|const|let|class) (\w+)", p, re.M)
    assert len(tops) > 80 and len(tops) == len(set(tops)), ("names used twice in the page", [n for n in tops if tops.count(n) > 1])
    back = json.loads(re.search(r"^const D = (.*);$", p, re.M)[1])
    assert back["title"] == "A </script> & <b>" and back["assumed"] == ["J1"]
    for c, b in back["ground"]:
        a = array.array("f"); a.frombytes(base64.b64decode(b))
        assert len(a) % 6 == 0 and all(map(math.isfinite, a)) and re.fullmatch("#[0-9a-f]{6}", c)
    if not shutil.which("node"):
        return print("node is not here, so the page's own sums are not checked")
    sight(d)
    film(d)
    # the Buildings button: which layers it is for, that a saved page remembers it, and that the checks count hidden buildings too
    line = [[[-40, 0.5], [-40, 10]]]
    b = drive.page({**d, "walls": [["BUILDING_LINE", 6.0, "#b39c8a", line], ["WALL", 2.0, "#9d9389", line]], "routes": [], "cars": []})
    sq = lambda x: [(x, 0), (x + 8, 0), (x + 8, 8), (x, 8), (x, 0)]
    w = drive.walled(lambda p: p, "MS_Buildings", 1.0, "#b39c8a", [sq(0), sq(20)], [7.5, 12.0]); assert len(w[5][0]["w"]) == 4 and len(w[5][0]["t"]) == 18, w
    assert node(drive.page({**d, "walls": [w], "routes": [], "cars": []}), "const a=[segs.length,segs[0][2].high,segs[7][2].high]; walls[0].high=0; raise(); return [...a,segs.length]") == [8, 7.5, 12, 0], "each building has its own height, and the layer can be left out"
    ask = "return [houses.any,houses.on,walls.map(w=>HOUSE.test(w.name)),segs.length]"
    hid = re.sub(r"^const KEPT = .*?;", 'const KEPT = {"walls":[6,2],"eyes":{},"mph":30,"houses":false};', b, flags=re.M)
    assert node(b, ask) == [True, True, [True, False], 2] and node(hid, ask) == [True, False, [True, False], 2]
    assert node(hid.replace(',"houses":false', ""), ask)[1], "a page saved before there was a button shows them"
    assert node(drive.page({**d, "walls": [], "routes": [], "cars": []}), "return houses.any") is False
    # the page's traffic against the window's
    r = random.Random(4); S = m.S; x0, y0, x1, y1 = V.scene(net, js)["box"]
    o = ((x0 + x1) / 2, (y0 + y1) / 2); tr = {t: sim.Track(x["pts"], x["zero"], S) for t, x in g["routes"].items()}
    ask, want = [], []
    for i in r.sample(range(len(g["cars"])), min(60, len(g["cars"]))):
        c = g["cars"][i]; k = r.randrange(len(c[3])); t = c[2] + k * g["dt"]
        if len(c[3]) > 1:
            ask.append([i, t]); want.append([[(q[1][0] - o[0]) / S, (q[1][1] - o[1]) / S, math.atan2(q[2][1], q[2][0])] for q in tr[c[1]].bodies(c[3][k], c[4])])
    J = g["J"]["J1"]; lights = [[x, r.uniform(0, 300)] for x in list(J["periods"]) * 40]
    feet = [r.uniform(0, 300) for _ in range(20)]
    got = node(p, "const A=%s;return [A[0].map(([i,t])=>bodies(cars[i],where(cars[i],t).x).map(b=>b[1])),A[1].map(([p,t])=>light(0,p,t)),A[2].map(t=>[...walkers(t)].length)]" % json.dumps([ask, lights, feet]))
    for a, b, k in zip(got[0], want, ask):
        assert len(a) == len(b) and all(M.dist(x[:2], y[:2]) < 0.03 and drive.turn_of(x[2], y[2]) < 0.03 for x, y in zip(a, b)), (k, a, b)
    assert got[1] == [sim.light(J["periods"][x], J["C"], t) for x, t in lights] and len(set(got[1])) > 2
    t = next(t for t, q in turns.items() if q[0] == "R"); r_ = list(g["routes"]).index(t)
    assert node(p, "const c={n:3,r:D.routes[%d]};let on=0;for(let t=0;t<60;t+=.01)on+=blink(c,t)/6000;return [[-60,-20,0,5].map(x=>signalling(c,x)),on]" % r_)[0] == [0, -1, -1, -1]
    # someone's place moves no faster than they walk, and they ease into and out of a walk
    got_ = node(p, "const o=[];for(let t=20;t<80;t+=.05){const a=new Map([...walkers(t)].map(q=>[q.n,q]));for(const q of walkers(t+.05)){const b=a.get(q.n);if(b)o.push([Math.hypot(q.p[0]-b.p[0],q.p[1]-b.p[1])/.05,Math.abs(q.go-b.go),q.go])}}return [o.length,Math.max(...o.map(q=>q[0]))/D.walk,Math.max(...o.map(q=>q[1])),Math.min(...o.map(q=>q[2])),Math.max(...o.map(q=>q[2]))]")
    assert got_[0] > 100 and got_[1] < 1.6 and got_[2] < 0.5 and got_[3] >= 0 and 0.99 < got_[4] < 1.01, got_
    assert got[2] == [len(V.people(g, S, t, 0)) for t in feet], (got[2], [len(V.people(g, S, t, 0)) for t in feet])


def street_works():
    """Cones, barriers, the works area, the works vehicle and the signs among them, in metres and in millimetres."""
    for S in (1.0, 1000.0):
        P = lambda *ps: [(x * S, y * S) for x, y in ps]
        block = lambda n, x, y, a=0.0: {"name": n, "p": (x * S, y * S), "a": a, "k": S}
        line = lambda c, w, *ps: ("line", P(*ps), c, w * S)
        ring = [(5 + 0.325 * math.cos(i * math.pi / 12), 0.325 * math.sin(i * math.pi / 12)) for i in range(25)]
        blocks = [block("Cone", 5, 0), block("Cone", 8, 0), block("Traffic Barrier", 0, 0), block("Traffic Barrier", 2.2, 0), block("Traffic Barrier", 0, 9, math.pi / 2), block("Temporary Base", 3, 3),
                  block("Cone", 500, 0)]
        lines = [line("#ff7f00", 0.1, *ring), line(works.AREA, 2, (10, 2), (20, 2)), line(works.VAN, 1.79, (30.35, 2), (35.15, 2)), line(works.VAN, 1.15, (30.1, 2), (30.4, 2)),
                 line(works.RAMP, 0.9, (40, 0), (41, 0)), line(works.WALKWAY, 1.2, (40, 1), (50, 1))]
        got = works.find({"blocks": blocks, "works": {"lines": lines}}, lambda p: p[0] < 100 * S, S)
        assert [(round(p[0] / S), lamp) for p, lamp in got["cones"]] == [(5, True), (8, False)], got["cones"]
        assert [round(b[2], 2) for b in got["barriers"]] == [2.2, 2.2, 2.52], ("a row of barriers meets end to end", got["barriers"])
        (front, way), = got["vans"]
        assert M.dist(front, (30.1 * S, 2 * S)) < 0.1 * S and abs(abs(way) - math.pi) < 1e-9, got["vans"]
        assert [round(r[2], 3) for r in got["ramps"]] == [1] and [(round(b[0][0] / S), round(b[0][1] / S)) for b in got["bases"]] == [(3, 3)]
        assert [c for c, _ in got["ground"]] == [works.MAT, works.EARTH, works.TRENCH] and abs(area(drive.ears(got["ground"][1][1])) / S / S - 20) < 1e-6
        assert works.blocking(got, [P((-50, 0.5), (50, 0.5))], S) > 2 and works.blocking(got, [P((-50, -9), (50, -9))], S) == 0
        # a sign stands where its plan symbol is, one among cones stays in the road, and one in millimetres is no giant
        f = {"b": [-1.13, 0, 1.13, 2], "o": []}
        sign = lambda n, x, y, a, face, tab="T_TM", k=S: {"name": n, "tab": tab, "p": (x * S, y * S), "a": a, "k": k, "face": face}
        east = -math.pi / 2
        out = signs.place([sign("Sign Symbolic", 0, 4, math.pi / 2, None), sign("Road Works Ahead-Road Works", -1, 6.3, east, f), sign("Sign Symbolic", 60, 4, 0, None),
                           sign("Directional Arrow-Keep Right", 20, 1, east, {"b": [-0.79, -0.79, 0.79, 0.79], "o": []}),
                           sign("Temporary Footway Closure-Temp Footway Closure", 30, 6, math.pi / 2, {"b": [-1555, 0, 1555, 2277], "o": []}, k=0.0004 * S)],
                          [P((-50, 1.75), (90, 1.75))], S, [], lambda p, way: (p[0], max(p[1], 4 * S)), [(20.5 * S, 1 * S)])[1]
        at = {(round(s["p"][0] / S, 1), round(s["p"][1] / S, 1)): s for s in out}
        assert set(at) == {(0, 4), (60, 4), (20, 1), (30, 6)} and at[0, 4]["kind"] == "sign" and at[60, 4]["kind"] == "blank", at
        assert at[0, 4]["frame"] and not at[0, 4]["post"] and abs(at[30, 6]["f"][0][2] * 3110 - 0.75) < 0.01 and drive.turn_of(at[30, 6]["a"], 0) < 1e-6, at[30, 6]
        # two signs close together, drawn as a layout draws them: each goes to its own symbol, though the other's is nearer. Neither is on a permanent post
        pair = lambda n, x, tab: [sign("Sign Symbolic", x, 4, math.pi / 2, None), sign(n, x - 1, 4 + 2.28, east, dict(f), tab)]
        for gap in (1.0, 1.67, 2.4):
            out = signs.place(pair("Signals Ahead", 0, "T_Furniture") + pair("Wait Here-Red light", -gap, "T_Temp"), [P((-50, 1.75), (90, 1.75))], S, [], lambda p, way: p)[1]
            assert sorted(round(s["p"][0] / S, 2) for s in out) == [-gap, 0] and all(s["kind"] == "sign" and s["frame"] and not s["post"] for s in out), (gap, out)
        # the same sign by itself: temporary on the street works layer, and permanent on any other
        for temp in (True, False):
            (one,) = signs.place([{**sign("Signals Ahead", 0, 4, east, f, "T_Furniture"), "temp": temp}], [P((-50, 1.75), (90, 1.75))], S, [], lambda p, way: p)[1]
            assert ("frame" in one) == temp == (not one["post"]), one
    (p,) = works.plates([("300 yds", (0.25, 0), -math.pi / 2, 0.3)])
    assert M.dist(p["p"], (0, 0)) < 1e-9 and p["face"]["o"][-1][5] == "300 yds"


if __name__ == "__main__":
    ground(); heads(); urban(); columns(); footpaths(); vehicles(); smooth(); boards(); street_works(); opened(); pages()
    print("3D drive checks passed")
