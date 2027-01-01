"""Opens the Traffic Model's windows on the sample crossroads, without CADCraft, and goes through their pages. Needs a screen: the
windows show for a few seconds.   python3 Tools/test_windows.py"""
import os, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.join(os.path.dirname(os.path.dirname(HERE)), "Shared")]
import tkinter as tk
import TrafficModel as TM, model as M, signals as G
from make_test import sample
sys.modules["__main__"] = TM                                     # the other windows take their buttons and colours from it


def main():
    try:
        root = tk.Tk(className="TrafficModel")
    except tk.TclError as e:
        return print("there is no screen here, so the windows are not opened:", e)
    bad = []
    root.report_callback_exception = lambda *e: bad.append("".join(traceback.format_exception(*e)))
    TM.traceback.print_exc = lambda *a, **k: bad.append(traceback.format_exc())      # what the windows would only print
    m = sample(1.0); c = m.get("C2"); c["gw"] = [o["id"] for o in m.opposers(c)]
    p = G.plan(m.get("J1")); n = G.Net(m); p["stages"] = n.suggest("J1"); p["green"] = [30, 15, 6]
    TM.App.work = lambda self: None                              # nothing to link to
    app = TM.App(root, None); app.view = app.model = m
    def edit(fn, label, again=None):
        fn(m)
        for w in (app.signals, app.anim):
            if w and w.alive(): w.fresh()
    app.edit = edit
    def wait(s):
        end = time.time() + s
        while time.time() < end:
            root.update(); time.sleep(0.01)
        assert not bad, bad[0]
    app.show(); wait(0.3)
    # the model check is in the panel, not a window of its own; a line opens its item, and the list comes back shorter once it is put right
    app.goto = app.choose; tops = lambda: [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
    texts = lambda w: [w.itemcget(i, "text") for i in w.find_all() if w.type(i) == "text"] if isinstance(w, tk.Canvas) else [w["text"]] if isinstance(w, tk.Label) else sum(map(texts, w.winfo_children()), [])
    was, c["flow"] = c["flow"], 0; app.press("check"); wait(0.3); n = len(m.check()); left = "Connector %s has no flow" % m.label("C2")
    app.light(None)
    assert not tops() and app.tiles["check"].on and left in texts(app.panel) and not any("linsig" in t.lower() for t in texts(app.panel))
    app.choose("C2"); wait(0.2); assert "Back to the model check: %d to look at" % n in texts(app.nextbar) and app.nextbar.winfo_manager()
    c["flow"] = was; app.built = None; app.choose(None); wait(0.2); assert left not in texts(app.panel)
    app.press("check"); wait(0.2); assert not app.checking and not app.tiles["check"].on
    # the buildings page: a place to type while nobody knows where the drawing is, and the map and what to add once they do
    import buildings as B
    app.press("buildings"); wait(0.3); s = app.site; assert not tops() and app.tiles["buildings"].on and any("match two places" in t for t in texts(app.panel)), texts(app.panel)
    fit = m.get("J1")["geo"] = B.Fit(0.5, 400000, 300000).keep(); g = B.Fit(*fit); at = g.grid(s.middle()); ring = [(at[0] + x, at[1] + y) for x, y in ((20, 20), (50, 20), (50, 50), (20, 50))]
    app.built = None; app.show(); s.found(at, [{"id": "w1", "ring": ring, "tag": None, "high": 8.2, "how": "survey"}], [("High St", [at, (at[0] + 50, at[1])])], (1, 0), 100, set()); s.fresh(); wait(0.3)
    assert len(s.near()) == 1 and "8.2" in texts(app.panel) and any("1 measured" in t for t in texts(app.panel)), texts(app.panel)
    app.press("buildings"); wait(0.2); assert not app.siting; m.get("J1").pop("geo")
    # back and forward through the connectors, and through what one may give way to; an exit can be made to only join
    import make_test
    tiles = lambda w: sum((([x] if isinstance(x, TM.Tile) else []) + tiles(x) for x in w.winfo_children()), [])
    press = lambda n: next(t for t in tiles(app.panel) if t.name == n).cmd()
    q, keep = make_test.roundabout(), (app.edit, m); app.view = app.model = q; app.cad = type("Cad", (), {"prompt": "", "stop_pick": lambda s: None})()
    app.edit = lambda fn, label, again=None: (fn(q), q.__dict__.pop("drawn", None), setattr(app, "built", None), app.show())
    ids = [c["id"] for c in q.order()]; app.choose(ids[0]); wait(0.2); seen = []
    for _ in ids: seen.append(app.selection); app.step_conn(1)
    assert seen == ids and app.selection == ids[0]; app.step_conn(-1); assert app.selection == ids[-1] and "12 of 12" in texts(app.panel)
    want = {o["id"] for o in q.opposers(q.get(ids[-1]))}; press("Add"); wait(0.2); got = app.giving; assert got in want
    press("Give way"); wait(0.2); assert q.get(ids[-1])["gw"] == [got] and app.giving == got; press("Gives way"); wait(0.2); assert not q.get(ids[-1])["gw"]
    app.step_give(1); assert app.giving != got; app.step_give(-1); assert app.giving == got; press("Done"); assert app.giving is None
    press("Roundabout"); wait(0.2); assert all(len(c["gw"]) == 3 for c in q.kind("conn")) and not any(t.name == "Roundabout" for t in tiles(app.panel))
    app.choose("A2"); wait(0.2); press("Only joins"); wait(0.2); assert q.get("A2")["join"] and q.get("A2")["dir"] == "in"; press("Only joins"); assert q.get("A2")["dir"] == "out"
    press("Turn round"); wait(0.2); assert q.get("A2")["dir"] == "in" and not q.conns(to="A2"); press("Turn round"); assert q.get("A2")["dir"] == "out"
    app.choose("A1.1"); wait(0.2); asked = []; app.ask = lambda mode, prompts, snap, done: asked.append((mode, done)); e, u = q.lane_end("A1.1", True); press("Stop line")
    asked[-1][1]([TM.M.add(e, u, -5)]); assert asked[-1][0] == "one" and abs(TM.M.dist(q.lane_end("A1.1", True)[0], e) - 5) < 0.01; press("Redraw"); n = len(q.conns()); pts = [tuple(p) for p in q.get("A1")["pts"]]
    asked[-1][1]([TM.M.add(pts[0], u, 5), pts[-1]]); assert asked[-1][0] == "points" and len(q.conns()) == n and TM.M.dist(q.lane_end("A1.1", True)[0], TM.M.add(e, TM.M.left(u), -1.75)) < 0.01; del app.ask
    app.tool, app.pick_mode = "split", "one"; app.options(); wait(0.2); assert {"10 m", "20 m", "40 m"} <= {t.name for t in tiles(app.strip)}; app.room = 15.0
    n = len(q.conns()); app.split("A1.1", TM.M.at(q.get("A1")["pts"], TM.M.length(q.get("A1")["pts"]) / 2)[0]); wait(0.2); assert len(q.kind("junc")) == 2 and len(q.conns()) == n + 1
    app.tool = app.pick_mode = None; app.room = 20.0; app.options()
    q = make_test.tee(cross=True); app.view = app.model = q; app.built = None; app.choose("A5.1"); wait(0.2); press("Side road"); wait(0.2)      # give way lines
    assert q.side_roads("A1") == {"A5", "A7"} and not any(q.owing(c) for c in q.kind("conn")); press("Main road"); wait(0.2); assert q.side_roads("A1") == {"A1", "A3"}
    q = make_test.tee(); app.view = app.model = q; app.built = None; app.choose(q.conns("A5.1")[0]["id"]); wait(0.2); press("Junction"); wait(0.2)
    assert sum(bool(c["gw"]) for c in q.kind("conn")) == 3 and not any(t.name == "Junction" for t in tiles(app.panel))
    q = M.Model(1.0); q.add_junction((0, 20)); app.view = app.model = q                     # one lane past street works: Junction sets the way that swings out, and is then not offered
    for x, y, far, way in ((-40, 2, -90, "in"), (40, 2, 90, "out"), (40, -2, 90, "in"), (-40, -2, -90, "out")): q.add_arm([(x, y), (far, y)], way, [3.25])
    a, b, c_, d = [x["id"] + ".1" for x in q.kind("arm")]; q.add_conn(a, b); q.add_conn(c_, d); out, on = q.conns(a)[0], q.conns(c_)[0]; q.set_via(out["id"], [(-20, -3), (20, -3)])
    for x in q.kind("arm"): x["lanes"][0]["sig"] = False
    app.built = None; app.choose(on["id"]); wait(0.2); press("Junction"); wait(0.2)
    assert out["gw"] == [on["id"]] and not on["gw"] and not any(t.name in ("Junction", "Suggested") for t in tiles(app.panel))
    app.cad = None; app.edit, app.view = keep; app.model = m; app.pick = app.pick_mode = app.built = None; app.choose(None); wait(0.2)
    app.open_signals(); w = app.signals; wait(0.5)
    for tab in ("ig", "late", "streams", "graph", "lanes"):
        w.tab = tab; w.show(); wait(0.2)
    assert len(w.bars.find_all()) > 10, "the timing bars are drawn"
    # A and B share a stage with no intergreen; moved to stages of their own, they have the measured one, and may be put back
    assert ("A", "B") not in w.ig and not w.net.clash(w.apart, ["A"], "B")
    edit(lambda q: G.plan(q.get("J1")).update(stages=[["A"], ["B"], ["C"], ["D"]], green=[20, 20, 15, 6]), ""); wait(0.5)
    assert ("A", "B") in w.ig and not w.net.clash(w.apart, ["A"], "B")
    w.pick_pair(("A", "B")); wait(0.2)
    w.toggle(0, "B", w.net.clash(w.apart, ["A"], "B")); wait(0.5)
    assert p["stages"][0] == ["A", "B"] and ("A", "B") not in w.ig, (p["stages"], w.ig)
    w.top.destroy(); app.open_flows(); wait(0.5); f = app.flows
    k, rs = next((k, rs) for k, rs in f.ways.items() if rs); way = f.route(m, rs[0]); first, last = m.get(rs[0][0])["a"], m.get(rs[0][-1])["b"]     # the whole way, lanes and all
    assert abs(TM.M.length(way) / m.S - m.lane_len(first) - m.lane_len(last) - sum(m.cruise(m.get(c))[0] for c in rs[0])) < 1 and TM.M.dist(way[-1], m.lane_end(last, True)[0]) < 0.01
    f.choose(k); wait(0.2); f.top.destroy()
    app.open_animate(); a, end = app.anim, time.time() + 20
    while not a.got and time.time() < end: wait(0.1)
    assert a.got and len(a.got["cars"]) > 50; wait(1)
    app.open_control(); w = app.control; wait(0.5)
    w.set_det(TM.sys.modules["control"].usual("radar")); w.choose("A1.1"); w.swap(0); wait(0.3)
    assert m.get("J1")["anim"]["det"]["A1.1"][0]["k"] == "video" and m.get("J1")["anim"]["det"]["*"][0]["k"] == "radar"
    w.drop_det(); w.compare(); end = time.time() + 300; wait(0.2); assert w.run      # a slow computer takes minutes
    while w.run and time.time() < end: wait(0.1)
    assert w.got and w.got_for == w.key and len(w.res.find_all()) > 40; w.hover(type("E", (), {"x": w.spots[0][0], "y": w.spots[0][1]})()); assert w.res.find_withtag("tip")
    w.compare(); wait(0.1); w.stop(); wait(0.3); assert not w.run and w.got
    assert {k for k, _ in w.got} == {"fixed", "va", "plan"}
    edit(lambda q: q.get("J1")["anim"].update(ctrl="plan"), ""); w.fresh(); wait(0.5); assert w.mode == "plan"
    w.choose("*"); w.set_fault("on", "far"); w.choose("A1.1"); w.set_fault("", "all"); wait(0.3); an = m.get("J1")["anim"]
    assert an["fault"] == {"*": {"k": "on", "w": "far"}, "A1.1": {}}, an; w.choose("*"); w.set_fault("", "all"); assert "fault" not in an; w.choose("A1.1"); wait(0.2)
    w.set_det(TM.sys.modules["control"].usual("video", "plan")); wait(0.3); an = m.get("J1")["anim"]
    assert an["look"]["det"]["A1.1"][1]["at"] == 100 and an["det"]["*"][0]["k"] == "radar", "each kind of control keeps its own detectors"
    for lane in ("A1.1", "*"):                                    # one taken away stays away when the other is changed
        w.choose(lane); w.set_det(TM.sys.modules["control"].usual("loop", "plan")[1:]); wait(0.2); w.change(0, "at", 80); wait(0.2)
        got = m.get("J1")["anim"]["look"]["det"][lane]; assert [d["at"] for d in got] == [80], got
        w.swap(0); wait(0.2); got = m.get("J1")["anim"]["look"]["det"][lane]; assert [(d["k"], d["at"]) for d in got] == [("mag", 80)], got
    edit(lambda q: q.get("J1")["anim"].update(ctrl="va"), ""); w.fresh(); wait(0.3); assert w.mode == "va"
    edit(lambda q: q.get("J1")["anim"].pop("look"), ""); end = time.time() + 20
    while not a.got and time.time() < end: wait(0.1)
    assert "live" in a.got["J"]["J1"] and a.loops; wait(1)
    w.top.destroy(); a.top.destroy(); wait(0.2); root.destroy()
    print("window checks passed")


if __name__ == "__main__":
    main()
