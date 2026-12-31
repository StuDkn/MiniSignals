"""Draws a sample crossroads through the real CADCraft link, for testing.
   python3 Tools/make_test.py 127.0.0.1:7997 [cli]"""
import math, os, sys, time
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


def roundabout(S=1.0, flow=100):
    """Four single lane arms with no signals, west, north, east then south, and the way round for every movement but a U-turn.
    Arm 2k + 1 is the entry and 2k + 2 the exit of the k-th."""
    m, R = M.Model(S), 14.0
    m.add_junction((40 * S, 40 * S))
    spin = lambda p, k: (lambda c, s: ((p[0] * c + p[1] * s) * S, (p[1] * c - p[0] * s) * S))(*((1, 0), (0, 1), (-1, 0), (0, -1))[k])
    for k in range(4):
        m.add_arm([spin(p, k) for p in ((-24, 5), (-90, 5))], "in", [3.5], o0=-1.75)
        m.add_arm([spin(p, k) for p in ((-24, -5), (-90, -5))], "out", [3.5], o0=-1.75)
        for x in ("A%d" % (2 * k + 1), "A%d" % (2 * k + 2)):
            m.lane(x + ".1")[1]["sig"] = False
        m.lane("A%d.1" % (2 * k + 1))[1]["sat"] = "inf"
    for k in range(4):
        for z in (1, 2, 3):
            c = m.add_conn("A%d.1" % (2 * k + 1), "A%d.1" % (2 * ((k + z) % 4) + 2)); c["flow"] = flow
            on = [(R * math.cos(math.radians(a)), R * math.sin(math.radians(a))) for a in range(155, 180 - 90 * z + 24, -25)]
            m.set_via(c["id"], [spin(p, k) for p in on])
    return m


def tee(S=1.0, main=300, side=60, turn=0.0, cross=False):
    """A side road (arm 5 in, 6 out) from the south onto a main road, west (1 in, 2 out) to east (3 in, 4 out), with no signals and no give ways
    yet. turn: degrees to turn the lot; cross: a crossroads, with arms 7 and 8 to the north."""
    m = M.Model(S)
    m.add_junction((30 * S, 30 * S))
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    P = lambda *ps: [((x * c - y * s) * S, (x * s + y * c) * S) for x, y in ps]
    ways = [((-10, 1.75), (-90, 1.75), (-10, -1.75), (-90, -1.75)), ((10, -1.75), (90, -1.75), (10, 1.75), (90, 1.75)), ((-1.75, -10), (-1.75, -80), (1.75, -10), (1.75, -80))]
    for a, b, d, e in ways + [((1.75, 10), (1.75, 80), (-1.75, 10), (-1.75, 80))] * cross:
        m.add_arm(P(a, b), "in", [3.5], o0=-1.75)
        m.add_arm(P(d, e), "out", [3.5], o0=-1.75)
    for a in m.kind("arm"):
        a["lanes"][0]["sig"] = False
        if a["dir"] == "in":
            a["lanes"][0]["sat"] = "inf"
    n = 3 + cross
    for i in range(n):
        for k in range(n):
            if i != k:
                m.add_conn("A%d.1" % (2 * i + 1), "A%d.1" % (2 * k + 2))["flow"] = main if {i, k} == {0, 1} else side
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
