"""Opens the Traffic Model's windows on the sample crossroads, without CADCraft, and goes through their pages. Needs a screen: the
windows show for a few seconds.   python3 Tools/test_windows.py"""
import os, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.join(os.path.dirname(os.path.dirname(HERE)), "Shared")]
import tkinter as tk
import TrafficModel as TM, signals as G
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
    w.top.destroy(); app.open_flows(); wait(0.5); app.flows.top.destroy()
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
