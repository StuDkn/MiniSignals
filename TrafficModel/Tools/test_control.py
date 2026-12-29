"""Checks of the signals that respond to traffic: they keep every intergreen and least green, serve everyone who asks,
run only the stages asked for, and see what each kind of detector would.   python3 Tools/test_control.py"""
import os, sys
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import control, model as M, signals as G, sim, trials
from make_test import sample
from make_links import linked
from test_sim import shared, touching


def crossing(split=False, arrow=False):
    """The sample crossroads with its crossing; split: its side road's stage also lets the walkers go."""
    m = sample(); c = m.get("C2"); c["gw"] = [o["id"] for o in m.opposers(c)]
    p = G.plan(m.get("J1")); n = G.Net(m); p["stages"] = n.suggest("J1"); p["green"] = n.least("J1")
    p["green"] = n.optimise("J1", 80)[0]
    if split:
        p["stages"], p["green"] = [["A", "B"], ["C", "D"]], [40, 25]; p["ig"].update({"C>D": -1, "D>C": -1})
    return m


def layouts():
    late = shared(); G.plan(late.get("J1"))["late"] = [{"A": 3}, {"A": 2}]
    return {"sample": crossing(), "walk with traffic": crossing(True), "one lane": shared(), "phase delays": late, "linked": linked()}


def obeys(a):
    """What was run, against the rules, from the record alone."""
    name, k, level, seed, mix, mode, *how = a
    m = layouts()[name]
    for j in m.kind("junc"):
        an = j.setdefault("anim", {}); an["ctrl"] = mode; an["det"] = {"*": control.usual(k)}; an["look"] = {"det": {"*": control.usual(k, "plan")}}
        if how: an["fault"] = {"*": {"k": how[0], "w": "all"}}
        if mix: an["mix"] = {"van": 10, "bus": 5, "hgv": 10}
    s = sim.Sim(m, "J1", 20, seed, level=level); r = s.run(); net = s.net; say = "%s, %s %s, %d%%, run %d%s" % (name, mode, k, 100 * level, seed, ", long ones" if mix else ", detectors " + control.FAULTS[how[0]].lower() if how else "")
    for j, cs in s.live.items():
        d = r["J"][j]
        for c in cs:
            assert c.on and len(c.ran) > 2, say
            for x, ws in c.on.items():
                for a_, b in ws[:-1]:
                    assert b - a_ >= c.min[x] - 1e-6, (say, x, a_, b, "shorter than its least green")
                for (y, z), v in c.ig.items():
                    if y == x and z in c.on:
                        for a_, b in ws:
                            for g, h in c.on[z]:
                                assert h <= a_ + 1e-6 or g >= b + v - 1e-6, (say, x, z, (a_, b), (g, h), "less than the intergreen of", v)
        assert all(0 <= a_ < d["C"] for ws in d["periods"].values() for a_, _ in ws)
    for ref, ws in r["on"].items():                              # nobody goes through a red; those who wait past the line leave later
        if ws and not any(x.gives for x in s.routes.values() if x.ref == ref):
            assert all(any(sim.light(ws, r["cyc"][ref], t - e) in "GA" for e in (0.25, 0.75, 1.25)) for t in r["passed"][ref]), (say, ref, "through red")
    late = [] if how else [c for c in s.cars if c.born < s.T - 400 and c.r.j == "J1"]
    assert not late or level > 1, (say, "waiting for ever", [(c.r.id, c.x, c.born) for c in late])
    never = [q for q in r["people"] if q[3] > s.T + 60 and q[2] < s.T - 200]
    assert not never, (say, "never let over", never[:3])
    hit = [v for v in touching(r, m.S).values() if v[0] > (0.5 if mix else 0.3)]
    return say, len(r["cars"]), r["delay"], r["stops"], r["walk_wait"], r["lost"], {j: d["base"] for j, d in r["J"].items()}, [(round(v[0], 1), v[1], v[2][1:], v[3][1:]) for v in hit]


def known(name, hit): return {hit[2][0].split(">")[0], hit[3][0].split(">")[0]} == {"C3", "C4"} and name.startswith(("sample", "walk"))      # two lanes that turn side by side there


def seeing():
    """What each kind of detector sees of a vehicle that drives up and stops, and what a lane's detectors cover."""
    for k, passing, standing in (("loop", True, True), ("mag", True, True), ("radar", True, False), ("video", True, True), ("track", True, True)):
        d = control.Detector("x", {**control.make(k, 10), "long": 2}, 100)
        assert d.look([(-9, -13.4, 8)], 0, "a") == passing and d.look([(-9, -13.4, 0)], 1, "a") == standing, k
        assert not d.look([(-13, -17.4, 8)], 2, "a") and not d.look([(-4, -8.4, 8)], 3, "a") and not d.look([], 4), k
        assert d.log and all(a < b for a, b in d.log)
    d = control.Detector("x", control.make("loop", 39), 28)
    assert d.near == 27 and d.far == 28, "none further back than the lane goes"
    m = crossing(); s = sim.Sim(m, "J1", 1, 1, ctrl="va"); short = [r for r in s.lanes if s.net.lanes[r].get("feeder")][0]
    assert all(d.far <= m.lane(short)[1]["short"] + 4 for c in s.live["J1"] for d in c.det if d.ref == short)
    m.get("J1")["anim"] = {"det": {"*": control.usual("radar"), "A1.1": control.usual("mag")}}
    s = sim.Sim(m, "J1", 1, 1, ctrl="va"); by = {}
    for d in s.live["J1"][0].det: by.setdefault(d.ref, set()).add(d.kind)
    assert by.pop("A1.1") == {"mag"} and all(k == {"radar"} for k in by.values()), by


def deciding():
    """A stage nobody wants is missed out; a green ends at a gap or at its longest; a side road without a detector is still served."""
    m = crossing(); m.kind("ped")[0]["flow"] = 1
    r = sim.Sim(m, "J1", 30, 1, ctrl="va").run(); n = [sum(k == q for a, _, k in r["J"]["J1"]["stages"]) for q in (1, 2, 3)]
    assert n[2] <= 4 and n[1] > 15, ("the walkers' stage without walkers", n)
    m = crossing(); a = m.get("J1").setdefault("anim", {}); a["max"] = {"0": [15, 9, 6]}
    s = sim.Sim(m, "J1", 30, 1, ctrl="va", level=1.4); s.run(); c = s.live["J1"][0]
    assert c.maxed > 10 and max(b - a_ for a_, b, k in c.ran if k == 1 and a_ > 0) < 9 + 7 + 30, c.maxed
    a["max"] = {"0": [1, 2]}; assert len(control.longest(G.Net(m), "J1")) == 3, "limits for other stages than there are now are not used"
    m = crossing(); m.get("J1")["anim"] = {"det": {"*": [{"k": "loop", "at": 60, "long": 2, "ext": 0}]}}
    x = sim.Sim(m, "J1", 20, 1, ctrl="va"); r = x.run(); assert all(len(r["passed"][q]) > 10 and r["passed"][q][-1] > 1000 for q in r["lanes"]), "badly placed detectors still let everyone go"
    m = shared(); a = [sim.run(m, "J1", 5, 1, "va", short=True) for _ in range(2)]; assert a[0] == a[1] and "cars" not in a[0]
    m = crossing(); assert "live" not in sim.Sim(m, "J1", 1, 1).J["J1"]
    m.get("J1")["anim"] = {"ctrl": "va"}; assert sim.Sim(m, "J1", 1, 1).J["J1"]["live"] == "va" and "live" not in sim.Sim(m, "J1", 1, 1, ctrl="fixed").J["J1"]
    # the same vehicles and people come at the same times however the signals work
    x, y = (sim.Sim(m, "J1", 15, 4, ctrl=c) for c in ("fixed", "va")); assert x.come == y.come == sim.Sim(m, "J1", 15, 4, ctrl="plan").come


def looking():
    """Looking ahead: it counts who is on the way and who has left, lets nobody wait past its limit, and beats actuation where there is room to look."""
    m = crossing(); s = sim.Sim(m, "J1", 15, 2, ctrl="plan"); c, step, out = s.live["J1"][0], s.step, []
    def watch(t):
        step(t)
        if t > 0 and t % 5 == 0:
            for r, b in c.book.items():
                out.append(abs(len(b.q) - sum(-b.up.far < x < 0 for x, _, _ in s.on_lane(r))))
    s.step = watch; r = s.run(); assert sum(out) / len(out) < 0.4 and "Look-ahead" in __import__("scene").control_words(r, "J1")[0], sum(out) / len(out)
    m = crossing(); m.get("J1")["anim"] = {"look": {"wait": 40}}; s = sim.Sim(m, "J1", 20, 1, ctrl="plan", level=1.3); c, seen = s.live["J1"][0], [0]
    tick = c.tick; c.tick = lambda t: (tick(t), seen.append(max((t - a for x, a in c.red.items() if x not in c.green), default=0)) if t > 0 else 0)
    s.run(); assert max(seen) < 40 + 45, ("one other stage may run first", max(seen))
    for at in ([1], [100], [40, 70], [0, 200], [5, 12]):         # odd places still let everyone through
        m = crossing(); m.get("J1")["anim"] = {"look": {"det": {"*": [control.make("loop", x) for x in at]}}}
        r = sim.Sim(m, "J1", 15, 1, ctrl="plan").run(); assert all(len(r["passed"][q]) > 8 and r["passed"][q][-1] > 700 for q in r["lanes"]), at
        assert r["delay"] < 60, (at, r["delay"])
    m = crossing()
    for a in m.kind("arm"):
        p, q = a["pts"][-2:]; d = M.dist(p, q); a["pts"][-1] = [p[i] + (q[i] - p[i]) * 220 / d for i in (0, 1)]
    r = trials.compare(m, "J1", modes=("va", "plan"), levels=(1.2,), runs=6); assert trials.verdict(r["va", 1.2], r["plan", 1.2], "delay") == "better", trials.difference(r["va", 1.2], r["plan", 1.2], "delay")


def faulty():
    """Detectors that go wrong: found out, nobody forgotten, and good ones believed."""
    def go(k, mode, f, watch=1, seed=1, name=crossing):
        m = name(); m.get("J1")["anim"] = {"det": {"*": control.usual(k)}, "look": {"det": {"*": control.usual(k, "plan")}}, "watch": watch, **({"fault": f} if f else {})}
        s = sim.Sim(m, "J1", 20, seed, ctrl=mode); return s.run(), s
    for mode in control.RUNS:
        for k in ("loop", "track"):
            r, s = go(k, mode, None); assert not s.live["J1"][0].found and not r["found"], (mode, k, "good detectors are believed", r["found"])
            for how in ("on", "off"):
                r, s = go(k, mode, {"*": {"k": how, "w": "all"}}); ds = s.live["J1"][0].det; n = {q[1] for q in r["found"]}
                assert n == {d.ref for d in ds} and all(0 < q[0] < 700 for q in r["found"]), (mode, k, how, r["found"])
                assert {q[3] for q in r["found"]} <= ({"on", "echo"} if how == "on" else {"off"}), r["found"]
                late = {x: r["passed"][x][-1] for x in r["lanes"]}; assert min(late.values()) > 1000, (mode, k, how, late)
        a, b = (go("loop", mode, {"*": {"k": "off", "w": "all"}}, w)[0] for w in (0, 1)); assert b["delay"] < 0.6 * a["delay"] and b["lost"] < a["lost"] / 3, (mode, a["delay"], b["delay"])
    r, s = go("loop", "va", {"*": {"k": "on", "w": "all"}, "A1.1": {}}); assert "A1.1" not in {q[1] for q in r["found"]}, "a lane may be left out"
    r, s = go("loop", "va", {"A1.1": {"k": "off", "w": "far"}}); assert [q[1:] for q in r["found"]] == [["A1.1", 39, "off"]] or [q[1] for q in r["found"]] == ["A1.1"], r["found"]
    d = control.Detector("x", {**control.make("loop", 10), "long": 2}, 100); d.fault = "miss"; n = 0      # about 3 in 10 are missed, and a missed one is missed throughout
    for i in range(1000):
        q = [d.look([(-9, -13, 8)], 3 * i), d.look([(-9, -13, 8)], 3 * i + 1)]; assert q[0] == q[1]; n += q[0]; d.look([], 3 * i + 2)
    assert 650 < n < 750, n
    d = control.Detector("x", control.make("loop", 10), 100); d.fault = "on"; assert not d.look([], -1) and d.look([], 0), "it goes wrong when the animation starts"


def showing():
    """The animation, the video and the 3D drive all show what the signals did."""
    import drive, json, scene, video
    from test_drive import NONE
    m = crossing(); m.get("J1")["anim"] = {"ctrl": "va"}; r = sim.run(m, "J1", 5); net = G.Net(m)
    det = scene.detectors(net, r["det"]); assert len(det) == len(r["det"]) and any(scene.seen(log, t) for _, log, _ in det for t in range(300))
    assert scene.control_words(r, "J1")[0] == "Vehicle actuated (VA) control" and "on average" in scene.stage_words(r, 100, "J1")
    d = drive.scene(net, ["J1"], r, NONE, "x"); assert json.dumps(d) and d["J"][0]["on"]["A"] and len(d["J"][0]["stages"]) > 6
    look = scene.scene(net, ["J1"]); look["det"] = det; x0, y0, x1, y1 = look["box"]; path = os.path.join(__import__("tempfile").gettempdir(), "ms_control_test.mp4")
    try:
        assert video.export(path, g=r, look=look, view=(min(video.W / (x1 - x0), video.H / (y1 - y0)), (x0 + x1) / 2, (y0 + y1) / 2), S=m.S, t0=100, t1=104, speed=5, title="x", only=None, say=lambda *a: None, stop=lambda: False) and os.path.getsize(path) > 1000
    finally:
        os.path.exists(path) and os.remove(path)


def comparing():
    """The comparison is fair and careful: no difference between a thing and itself, and no word where the runs do not settle it."""
    m = crossing(); r = trials.compare(m, "J1", levels=(1.0,), runs=4, minutes=5); a, b = r["fixed", 1.0], r["va", 1.0]
    assert len(a) == len(b) == 4 and trials.difference(a, a, "delay") == (0, 0) and trials.verdict(a, a, "delay") == ""
    q = lambda *v: [{"delay": x, "through": x} for x in v]
    assert trials.verdict(q(10, 12, 11), q(8, 10, 9.1), "delay") == "better" and trials.verdict(q(10, 12, 11), q(8, 10, 9.1), "through") == "worse"
    assert trials.verdict(q(10, 12, 11), q(5, 20, 8), "delay") == ""
    assert trials.compare(m, "J1", runs=2, minutes=5, stop=lambda: True) is None
    best = trials.longest(m, "J1", runs=1, minutes=5); low = G.Net(m).least("J1"); assert len(best["0"]) == 3 and all(x >= l for x, l in zip(best["0"], low)), best
    assert trials.able(m, "J1") == "" and "stages" in trials.able(sample(), "J1") and "junction" in trials.able(M.Model(1.0), None)


if __name__ == "__main__":
    with Pool(max(1, min(6, (os.cpu_count() or 2) - 1))) as p:
        for q in [p.apply_async(f) for f in (seeing, deciding, looking, faulty, showing, comparing)]: q.get()
    jobs = [(n, k, l, s, False, c) for c in control.RUNS for n in layouts() for k in control.SETS for l, s in ((0.3, 1), (1.0, 2), (1.25, 3))]
    jobs += [(n, "loop", 1.0, s, True, c) for c in control.RUNS for n in layouts() for s in (1, 2, 3)]
    jobs += [(n, k, 1.0, 2, False, c, how) for c in control.RUNS for n in layouts() for k in ("loop", "track") for how in ("on", "off", "miss")]
    with Pool(max(1, min(8, (os.cpu_count() or 2) - 1))) as p:
        for *x, hits in p.imap(obeys, jobs, 1):
            print("%-52s %4d vehicles, delay %5.1f s, %.2f stops, walkers wait %3.0f s, %d not seen, cycle %s" % tuple(x))
            assert not [h for h in hits if not known(x[0], h)], (x[0], hits)
    print("signal control checks passed")
