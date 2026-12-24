"""Two four-arm junctions, each with right turns that give way, against LinSig 3's own capacities.

The figures are from a published report: Brigg Link Road appendices, North Lincolnshire Council's local plan
examination library. Turns are given as arm to arm; each row is (turning flows, stage greens, {lanes: (saturation
flows, LinSig's capacity)})."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model as M, signals as G

ONE = [([[0, 4, 14, 88], [73, 0, 63, 762], [4, 13, 0, 23], [109, 634, 89, 0]], [6, 55, 8], {"1": ([1758], 145), "2+2r": ([1897, 1868], 1250), "3": ([1756], 176), "4+4r": ([1820, 1823], 1167)}),
       ([[0, 4, 16, 98], [82, 0, 70, 851], [4, 15, 0, 26], [122, 708, 99, 0]], [6, 54, 9], {"1": ([1759], 160), "2+2r": ([1897, 1868], 1229), "3": ([1754], 195), "4+4r": ([1820, 1823], 1147)}),
       ([[0, 4, 23, 137], [87, 0, 70, 851], [4, 15, 0, 26], [129, 708, 99, 0]], [6, 52, 11], {"1": ([1761], 198), "2+2r": ([1897, 1868], 1191), "3": ([1754], 234), "4+4r": ([1818, 1823], 1106)})]
TWO = [([[0, 275, 0, 8], [245, 0, 14, 452], [0, 42, 0, 58], [5, 566, 26, 0]], [26, 4, 12], {"1+1l": ([1811, 1785], 428), "2+2r": ([1960, 1847], 1491), "3": ([1840], 148), "4+4r": ([1963, 1848], 889)}),
       ([[0, 138, 0, 4], [122, 0, 14, 456], [0, 42, 0, 56], [3, 569, 26, 0]], [29, 4, 9], {"1+1l": ([1811, 1785], 336), "2+2r": ([1961, 1847], 1469), "3": ([1840], 183), "4+4r": ([1964, 1848], 1019)}),
       ([[0, 83, 0, 3], [107, 0, 29, 562], [0, 7, 0, 19], [4, 611, 37, 0]], [31, 4, 7], {"1+1l": ([1811, 1785], 278), "2+2r": ([1958, 1847], 1498), "3": ([1831], 182), "4+4r": ([1964, 1848], 1088)}),
       ([[0, 42, 0, 2], [53, 0, 29, 563], [0, 7, 0, 19], [2, 613, 37, 0]], [31, 4, 7], {"1+1l": ([1811, 1785], 281), "2+2r": ([1958, 1847], 1459), "3": ([1831], 225), "4+4r": ([1964, 1848], 1088)}),
       ([[0, 125, 0, 4], [160, 0, 29, 561], [0, 7, 0, 19], [6, 609, 37, 0]], [31, 4, 7], {"1+1l": ([1811, 1785], 277), "2+2r": ([1958, 1847], 1537), "3": ([1831], 121), "4+4r": ([1963, 1848], 1055)})]
# lanes: name -> (turns it takes, short length in PCU, phase, arrow, room past the line, room before it holds up the lane)
LANES1 = {"1": ("LAR", 0, "F", "", 1, 1), "2": ("LA", 0, "D", "", 2, 2), "2r": ("R", 20, "C", "", 4, 4), "3": ("LAR", 0, "E", "", 2, 1), "4": ("LA", 0, "B", "", 2, 2), "4r": ("R", 8, "A", "", 4, 4)}
LANES2 = {"1": ("R", 0, "C", "", 2.6, 2.6), "1l": ("LA", 6.8, "C", "", 2, 2), "2": ("LA", 0, "A", "", 2, 2), "2r": ("R", 7.8, "A", "E", 3, 3), "3": ("LAR", 0, "D", "", 1, 0), "4": ("LA", 0, "B", "", 2, 2), "4r": ("R", 3.5, "B", "", 3, 3)}
IG1 = "AD5 AE5 AF5 AI5 BC5 BE5 BF6 BH11 BI5 CB5 CE5 CF5 CG5 DA5 DE6 DF5 DG5 DJ10 EA5 EB5 EC5 ED5 EH10 EJ8 FA5 FB5 FC5 FD5 FH9 FJ10 GC6 GD6 HB5 HE5 HF5 IA5 IB5 JD5 JE5 JF5"
IG2 = "AC5 AD6 BC6 BD5 BE5 CA5 CB5 CE5 DA5 DB7 DE5 EB6 EC5 ED6"
TURN = {"L": 1, "A": 2, "R": 3}


def build(lanes, stages, ig, walk):
    m = M.Model(1.0)
    m.add_junction((26, 26))
    way = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    line = lambda d: [(d[0] * s, d[1] * s) for s in (14, 360)]
    ins, outs, at, conn = [], [], {}, {}
    for n, d in enumerate(way):
        a = m.add_arm(line(d), "in", [3.5], o0=-3.5)
        for k, v in lanes.items():
            if k[0] == str(n + 1) and v[1]:
                m.add_lane("A%d.1" % (n + 1), k[1].upper(), v[1] * M.PCU)
    for d in way:
        m.add_arm(line(d), "out", [3.65], o0=3.65)
    arms = m.kind("arm")
    for n in range(4):
        for l in arms[n]["lanes"]:
            k = next(k for k, v in lanes.items() if k[0] == str(n + 1) and bool(v[1]) == bool(l["short"]))
            at[k] = "%s.%d" % (arms[n]["id"], l["id"])
            l.update(ph=lanes[k][2], ar=lanes[k][3], sat="typed", store=lanes[k][4], free=lanes[k][5])
    for k, v in lanes.items():
        for t in v[0]:
            to = arms[4 + (int(k[0]) - 1 + TURN[t]) % 4]
            conn[int(k[0]) - 1, t] = m.add_conn(at[k], "%s.%d" % (to["id"], to["lanes"][0]["id"]))
    for n in range(4):
        conn[n, "R"]["gw"] = [conn[(n + 2) % 4, t]["id"] for t in "AL"]
    for ph, n in walk.items():
        d = way[n]
        m.add_ped(*[(d[0] * 11 + d[1] * e, d[1] * 11 - d[0] * e) for e in (-6, 6)])["ph"] = ph
    p = G.plan(m.get("J1"))
    ph = sorted(set("".join(stages)))
    p["stages"], p["min"] = [list(s) for s in stages], {h: 4 for h in ph}
    p["ig"] = {a + ">" + b: -1 for a in ph for b in ph if a != b}
    p["ig"].update({z[0] + ">" + z[1]: int(z[2:]) for z in ig.split()})
    return m, at, conn


worst = {}
for name, rows, model in (("one", ONE, build(LANES1, ["ACHJ", "BD", "EFGI"], IG1, {"H": 0, "G": 1, "J": 2, "I": 3})),
                          ("two", TWO, build(LANES2, ["AB", "AE", "CD"], IG2, {}))):
    m, at, conn = model
    for od, green, lanes in rows:
        for (n, t), c in conn.items():
            c["flow"] = od[n][(n + TURN[t]) % 4]
        for k, (sat, _cap) in lanes.items():
            for z, s in zip(k.split("+"), sat):
                m.lane(at[z])[1]["s"] = s
        m.get("J1")["sig"]["green"] = list(green)
        r = G.Net(m).solve()
        assert r["junctions"]["J1"]["cycle"] == (90 if name == "one" else 60)
        for k, (_sat, cap) in lanes.items():
            e = sum(r["lanes"][at[z]]["cap"] for z in k.split("+")) / cap - 1
            worst[name, k] = max(worst.get((name, k), 0), e, key=abs)
for (name, k), e in worst.items():
    print("junction %s, lane %s: furthest from LinSig %+.1f%%" % (name, k, 100 * e))
    assert abs(e) < (0.16 if k in ("1", "3") else 0.025), (name, k, e)
print("LinSig 3 checks passed")
