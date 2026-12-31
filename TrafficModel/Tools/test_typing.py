"""Types into the Traffic Model's value boxes, with a slow stand-in for CADCraft, and checks that nothing typed is lost. Needs a screen.
python3 Tools/test_typing.py"""
import copy, os, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.join(os.path.dirname(os.path.dirname(HERE)), "Shared")]
import tkinter as tk
import TrafficModel as TM, cad, signals as G
from make_test import sample


class Link:
    """Keeps the drawing's items as CADCraft would, and takes its time over each change."""
    connect, prompt, tags = "test:0", "", {}
    def __init__(self, m): self.items, self.rev, self.no, self.drawn = copy.deepcopy(m.items), 1, False, 0
    def state(self): return {"doc": (0, "", "Test"), "title": "Test", "rev": self.rev, "busy": False, "prompt": "Command:", "sel": []}
    def read_all(self):
        return 1.0, [(copy.deepcopy(i), i["pts"] if "pts" in i else [i["pos"]] if "pos" in i else []) for i in self.items.values()]
    def draw(self, m, extra=(), also=""):
        time.sleep(0.4)
        if self.no:
            raise ValueError("CADCraft said no")
        self.items, self.rev, self.drawn = copy.deepcopy(m.items), self.rev + 1, self.drawn + 1
    def stop_pick(self): pass
    def zoom(self, *a): pass
    def close(self): pass


def main():
    try:
        root = tk.Tk(className="TrafficModel")
    except tk.TclError as e:
        return print("there is no screen here, so nothing is typed:", e)
    cad.port_open = lambda c: True
    m = sample(1.0)
    link = Link(m); app = TM.App(root, link); wrong = []
    root.report_callback_exception = lambda *e: wrong.append("".join(traceback.format_exception(*e)))
    def wait(s):
        end = time.time() + s
        while time.time() < end:
            root.update(); time.sleep(0.005)
    def boxes(w=None):
        return sum(([k] if type(k) is tk.Entry else boxes(k) for k in (w or app.panel).winfo_children()), [])
    def flow(k, c="C2"): return G.flow_in(app.view, link.items[c], k)
    def typing(e, s, key=None):
        e.focus_force(); wait(0.02); e.delete(0, "end"); e.insert(0, s)
        if key: e.event_generate(key)
    PAD = "<Return>" if os.name == "nt" else "<KP_Enter>"         # Windows gives both Enter keys the one name
    def check(name, ok):
        print(("ok    " if ok else "WRONG ") + name); ok or wrong.append(name)
    wait(1.2); app.choose("C2"); wait(0.2)
    typing(boxes()[0], "111", "<Return>"); wait(0.9); check("Enter", flow("AM") == 111)
    typing(boxes()[0], "222", PAD); wait(0.9); check("Enter on the number pad", flow("AM") == 222)
    typing(boxes()[0], "333", "<Return>"); typing(boxes()[1], "44"); wait(0.8)           # the first change comes back while the next is typed
    e = root.focus_get(); check("what is being typed stays there", isinstance(e, tk.Entry) and e.get() == "44" and e is boxes()[1])
    if isinstance(e, tk.Entry): e.event_generate("<Return>")
    wait(0.9); check("and Enter then saves both", (flow("AM"), flow("PM")) == (333, 44))
    link.no = True; typing(boxes()[0], "555", "<Return>"); wait(0.9); link.no = False
    check("a refused number is not left showing", boxes()[0].get() == "333")
    typing(boxes()[0], "555", "<Return>"); wait(0.9); check("and it can be typed again", flow("AM") == 555)
    typing(boxes()[0], "1,250", "<Return>"); wait(0.9); check("a comma in the number", flow("AM") == 1250)
    typing(boxes()[0], "66"); app.choose("C3"); wait(0.9); check("choosing something else saves what was typed", flow("AM") == 66 and boxes()[0].get() == "%g" % flow("AM", "C3"))
    typing(boxes()[0], "abc", "<Return>"); wait(0.3); check("words are refused, and it says so", boxes()[0].get() != "abc" and "number" in app.say.cget("text"))
    typing(boxes()[0], "67"); app.tiles["fit"].event_generate("<Button-1>"); wait(0.9); check("pressing a button saves it too", flow("AM", "C3") == 67)
    n = link.drawn; typing(boxes()[0], "77", "<Return>"); wait(1.4); check("one change is sent once", link.drawn == n + 1)
    app.open_flows(); wait(0.5); w = app.flows; k = next(k for k in w.cells if w.ways.get(k)); typing(w.cells[k][0], "88", PAD); wait(0.9)
    check("the number pad in the Flows table", w.od.get(k) == 88)
    w.top.destroy(); app.open_control(); w = app.control; wait(0.8); w.choose("A1.1"); wait(0.3); n = len(boxes(w.left)); e = boxes(w.left)[0]; was = e.get()
    typing(e, "41"); w.choose("*"); wait(0.3); check("text never moves to another lane's box", all(b.get() != "41" for b in boxes(w.left)))
    root.destroy()
    if wrong: sys.exit("\n".join(wrong))
    print("typing checks passed")


if __name__ == "__main__":
    sys.modules["TrafficModel"] = TM
    sys.modules["__main__"] = TM
    main()
