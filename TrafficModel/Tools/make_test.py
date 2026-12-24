"""Draws a sample crossroads through the real CADCraft link, for testing.
   python3 Tools/make_test.py 127.0.0.1:7997 [cli]"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cad, model as M


def sample(S=1.0, o=(0.0, 0.0)):
    m = M.Model(S)
    P = lambda *ps: [((x + o[0]) * S, (y + o[1]) * S) for x, y in ps]
    m.add_junction(P((22, 24))[0]); m.items["J1"]["name"] = "High St / Park Rd"
    w = m.add_arm(P((-14, 7), (-45, 7), (-75, 12)), "in", [3.25, 3.25], name="High St West")       # traffic heading east
    m.add_arm(P((14, 7), (75, 7)), "out", [3.65])
    m.add_arm(P((14, -7), (75, -7)), "in", [3.25, 3.25], [0, 2.0], name="High St East")
    m.add_arm(P((-14, -7), (-75, -7)), "out", [3.65])
    m.add_arm(P((4, -14), (4, -70)), "out", [3.5])
    m.add_arm(P((-4, -14), (-4, -70)), "in", [3.5], name="Park Rd")
    m.add_lane("A3.1", "L", 20.0)
    c = [m.add_conn(*x) for x in (("A1.1", "A2.1"), ("A1.2", "A5.1"), ("A3.1", "A4.1"), ("A3.3", "A5.1"),
                                  ("A6.1", "A4.1"), ("A6.1", "A2.1"))]
    for k, f in zip(c, (420, 95, 510, 130, 85, 160)):
        k["flow"] = f
    c[1]["gw"] = [c[2]["id"]]
    for r, p in (("A1.1", "A"), ("A1.2", "A"), ("A3.1", "B"), ("A3.2", "B"), ("A3.3", "B"), ("A6.1", "C")):
        m.lane(r)[1]["ph"] = p
    m.add_ped(P((-10, 9.5))[0], P((-10, -9.5))[0])["ph"] = "D"
    for p in ((-88, 0), (88, 0), (-2, -84)):
        m.add_zone(P(p)[0])
    return m


if __name__ == "__main__":
    c = cad.Cad(sys.argv[2] if len(sys.argv) > 2 else cad.find_cli(), sys.argv[1])
    c.tool("new_drawing", metric=True)
    c.prepare()
    S = c.scale()
    m = sample(S)
    t = time.time(); c.draw(m); print("draw %.2fs" % (time.time() - t))
    t = time.time(); f = c.read(); print("read %.2fs" % (time.time() - t), len(f), "items", len(c.tags), "objects, scale", S)
    n = M.Model(S); print("moved:", n.load(f), "same:", n.items == m.items)
    for r in n.check(): print(r)
    c.run("zoom", mode="extents")
