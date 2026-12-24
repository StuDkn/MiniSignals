"""Two linked junctions for testing: a crossroads and a T, 220 m apart, joined both ways. Draws them in a new drawing:
   python3 Tools/make_links.py 127.0.0.1:7997 [cli]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cad, flows as F, model as M, signals as G


def linked(S=1.0, cycle=90):
    m = M.Model(S)
    P = lambda *ps: [(x * S, y * S) for x, y in ps]
    one, two = m.add_junction(P((22, 26))[0])["id"], m.add_junction(P((242, 26))[0])["id"]
    m.get(one)["name"], m.get(two)["name"] = "Mill Lane / Station Road", "Mill Lane / Bridge Street"
    def arm(j, way, x0, y0, x1, y1, widths, name=""): return m.add_arm(P((x0, y0), (x1, y1)), way, widths, junc=j, name=name)["id"]
    w1, w2 = arm(one, "in", -15, 6.6, -95, 6.6, [3.25, 3.25], "Mill Lane West"), arm(one, "out", -15, -3.65, -95, -3.65, [3.5])
    e1, e2 = arm(one, "out", 15, 3.65, 60, 3.65, [3.5]), arm(one, "in", 15, -6.6, 95, -6.6, [3.25, 3.25])
    s1, s2 = arm(one, "in", -3.65, -15, -3.65, -85, [3.5], "Station Road South"), arm(one, "out", 3.65, -15, 3.65, -85, [3.5])
    n1, n2 = arm(one, "in", 3.65, 15, 3.65, 85, [3.5], "Station Road North"), arm(one, "out", -3.65, 15, -3.65, 85, [3.5])
    W1, W2 = arm(two, "in", 205, 6.6, 125, 6.6, [3.25, 3.25], "Mill Lane"), arm(two, "out", 205, -3.65, 160, -3.65, [3.5])
    E1, E2 = arm(two, "out", 235, 3.65, 315, 3.65, [3.5]), arm(two, "in", 235, -3.65, 315, -3.65, [3.5], "Mill Lane East")
    S1, S2 = arm(two, "in", 216.35, -15, 216.35, -85, [3.5], "Bridge Street"), arm(two, "out", 223.65, -15, 223.65, -85, [3.5])
    con = lambda a, i, b, k=1: m.add_conn("%s.%d" % (a, i), "%s.%d" % (b, k))
    wl, wa, wr = con(w1, 1, n2), con(w1, 1, e1), con(w1, 2, s2)
    el, ea, er = con(e2, 1, s2), con(e2, 1, w2), con(e2, 2, n2)
    sl, sa, sr = con(s1, 1, w2), con(s1, 1, n2), con(s1, 1, e1)
    nl, na, nr = con(n1, 1, e1), con(n1, 1, s2), con(n1, 1, w2)
    for c, gw in ((wr, (ea, el)), (er, (wa, wl)), (sr, (na, nl)), (nr, (sa, sl))):
        c["gw"] = [o["id"] for o in gw]
    Wa, Wr, El, Ea = con(W1, 1, E1), con(W1, 2, S2), con(E2, 1, S2), con(E2, 1, W2)
    con(S1, 1, W2), con(S1, 1, E1)
    Wr["gw"] = [Ea["id"], El["id"]]
    con(e1, 1, W1, 1), con(e1, 1, W1, 2), con(W2, 1, e2, 1), con(W2, 1, e2, 2)
    for a, p in ((w1, "A"), (e2, "B"), (s1, "C"), (n1, "D"), (W1, "A"), (E2, "B"), (S1, "C")):
        for l in m.get(a)["lanes"]:
            l["ph"] = p
    for a in (s1, n1):                                            # one lane, so nothing gets past a waiting right turner
        m.get(a)["lanes"][0]["free"] = 0
    for x, p, j in ((-11, "E", one), (231, "D", two)):
        c = m.add_ped(*P((x, 8.2), (x, -5.2)))
        c["ph"], c["flow"], c["j"] = p, 180, j
    F.add_zones(m)
    z = {**{x["in"]: x["id"] for x in m.kind("zone")}, **{x["out"]: x["id"] for x in m.kind("zone")}}
    for a, b, q in ((w1, E1, 380), (w1, S2, 110), (w1, n2, 60), (w1, s2, 80), (s1, n2, 120), (s1, E1, 60), (s1, w2, 50), (n1, s2, 110), (n1, E1, 40),
                    (n1, w2, 60), (E2, w2, 360), (E2, S2, 70), (E2, n2, 60), (S1, w2, 120), (S1, E1, 90), (S1, s2, 40)):
        F.put(m, z[a], z[b], q)
    assert F.apply(m) == [], "a flow has no way through"
    net = G.Net(m)
    for j in (one, two):
        p = net.plan(j)
        p["stages"] = net.suggest(j)
        p["green"] = net.least(j)
        p["green"] = net.tune(j, cycle)[0][0]
    def delay(off): net.plan(two)["off"] = off; return sum(j["delay"] for j in net.solve()["junctions"].values())
    net.plan(two)["off"] = min(range(0, cycle, 3), key=delay)
    return m


if __name__ == "__main__":
    c = cad.Cad(sys.argv[2] if len(sys.argv) > 2 else cad.find_cli(), sys.argv[1])
    c.tool("new_drawing", metric=True)
    c.prepare()
    m = linked(c.scale())
    m.get("J1")["anim"] = {"mix": {"van": 10, "bus": 3, "hgv": 5}}
    c.draw(m)
    c.run("zoom", mode="extents")
