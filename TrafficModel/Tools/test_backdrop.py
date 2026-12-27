"""Checks how layers of the drawing are read for the Animate window.   python3 Tools/test_backdrop.py"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE)]
import backdrop as B


class Fake:
    """Stands in for CADCraft."""
    def __init__(self, layers, entities, answers): self.layers, self.entities, self.answers = layers, entities, answers
    def tool(self, name, **a):
        if name == "inspect_drawing":
            return {"layers": self.layers}
        es = [e for e in self.entities if (e["layer"] == a["layer"] if "layer" in a else e["type"] == a["type"])]
        part = es[a["offset"]:a["offset"] + a["limit"]]
        return {"count": len(es), "returned": len(part), "entities": part}
    def lisp(self, code): return next(v for k, v in self.answers if k in code)


near = lambda p, q, d=1e-6: math.dist(p, q) < d
if __name__ == "__main__":
    # curves: a half circle as a bulge, an ellipse, a spline through its ends
    p = B.corners([{"p": {"x": 0, "y": 0}, "bulge": 1}, {"p": {"x": 10, "y": 0}}], False)
    assert near(p[0], (0, 0)) and near(p[-1], (10, 0)) and all(abs(math.dist(q, (5, 0)) - 5) < 1e-9 for q in p) and min(q[1] for q in p) < -4.9, p
    p = B.shapes({"type": "ellipse", "center": {"x": 1, "y": 1}, "major": {"x": 0, "y": 4}, "ratio": 0.5, "start": 0, "end": math.pi / 2})[0][1]
    assert near(p[0], (1, 5)) and near(p[-1], (-1, 1)), p
    p = B.spline({"control": [(0, 0), (0, 10), (10, 10), (10, 0)], "knots": [0, 0, 0, 0, 1, 1, 1, 1], "degree": 3})
    assert near(p[0], (0, 0)) and near(p[-1], (10, 0)) and any(near(q, (5, 7.5)) for q in p), p
    # clipping, with the dashes staying where they would be
    (p,) = B.pieces([(-100, 0), (100, 0)], (-10, -10, 10, 10), None)
    assert near(p[0], (-10, 0)) and near(p[-1], (10, 0)), p
    p = B.pieces([(-100, 0), (100, 0)], (-10, -10, 10, 10), [4, -2])
    assert [(round(a[0], 6), round(b[0], 6)) for a, b in p] == [(-10, -6), (-4, 0), (2, 6), (8, 10)], p
    assert not B.pieces([(-100, 50), (100, 50)], (-10, -10, 10, 10), None)
    # colours
    assert [B.colour(c, "#010203") for c in ("Red", "Color 30", "ByLayer", "12,200,14", "7", "0,0,0")] == ["#ff0000", "#ff7f00", "#010203", "#0cc80e", "#ffffff", B.PLAIN]
    # a block turned by 90 degrees at double size: what is on layer 0 in it takes the block's layer, the rest keeps its own
    ins = {"handle": "A", "type": "Block Reference", "layer": "LINING", "color": "ByLayer",
           "geometry": {"type": "insert", "block": "ARW", "insert": {"x": 100, "y": 50}, "rotation": math.pi / 2, "scale": {"x": 2, "y": 2}, "cols": 1, "rows": 1}}
    line = {"handle": "B", "type": "Line", "layer": "KERBS", "color": "ByLayer", "geometry": {"type": "line", "a": {"x": 0, "y": 0}, "b": {"x": 30, "y": 0}}}
    ls = [{"name": n, "color": c, "linetype": "Continuous"} for n, c in (("0", "White"), ("LINING", "Yellow"), ("KERBS", "Green"))]
    said = [("tblsearch \"BLOCK\"", "0 *\t2 ARW\t10 1,0\n0 LINE\t8 0\t10 1,0\t11 6,0\t\n0 LINE\t8 KERBS\t62 1\t10 1,0\t11 1,3\t\n"),
            ("handent", "B\tDSH\t2"), ("ltscale", "1\n2 DSH\t0 LTYPE\t49 5\t49 -2.5\t")]
    see = lambda *names: B.read(Fake(ls, [ins, line], said), names, (-1000, -1000, 1000, 1000), 1.0)[0]
    a = see("LINING")
    assert len(a) == 1 and a[0][2] == "#ffff00" and near(a[0][1][0], (100, 50)) and near(a[0][1][1], (100, 60)), a
    a = see("kerbs")
    dash = [x for x in a if x[2] == "#00ff00"]; red = [x for x in a if x[2] == "#ff0000"]
    assert [(x[1][0][0], x[1][-1][0]) for x in dash] == [(0, 10), (15, 25)] and len(red) == 1 and near(red[0][1][1], (94, 50)), a
    poly = {"handle": "C", "type": "3D Polyline", "layer": "KERBS", "color": "ByLayer", "geometry": {"type": "polyline3d", "closed": True, "points": [{"x": 0, "y": 0, "z": 70}, {"x": 9, "y": 0, "z": 71}, {"x": 9, "y": 5, "z": 72}]}}
    a = B.read(Fake(ls, [ins, poly], [said[0], ("handent", ""), said[2]]), ["KERBS"], (-1000, -1000, 1000, 1000), 1.0, False)[0]
    assert [x[1] for x in a] == [[(0, 0), (9, 0), (9, 5), (0, 0)]], a        # a survey's kerb, from above; and not what is in blocks
    many = [dict(line, handle=str(i)) for i in range(B.MOST + 700)]
    assert B.read(Fake(ls, many, [said[0], ("handent", ""), said[2]]), ["KERBS"], (-9, -9, 9, 9), 1.0)[1]
    print("layer checks passed")
