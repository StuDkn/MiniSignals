"""Draws the generic drawing frames, Mini_Signals/Frames/MS Frame A4.dwg ... A0.dwg.

Each is a sheet in millimetres with its corner at 0,0 (A4 to A0, landscape, and
"... Portrait.dwg" for portrait): a border 10 mm in, and in the bottom right
corner a title block the same size on every sheet, holding the company, client, project,
drawing title, a revisions box, and scale / size / drawn / date / checked /
approved / drawing number / revision. The entries are attributes, so they can
be filled in with ATTEDIT once the frame is on a layout. Everything is on
layer 0, so it takes the layer the frame is inserted on.

The drawing template button (MSLayout in MiniSignals.lsp) puts the frame on a
layout and fits a viewport around the title block; the sizes here and
*ms-sheets* / *ms-titleblock* there must agree.

    python3 make_frames.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_signs import CC, ROOT     # noqa: E402

OUT = os.path.join(ROOT, "Frames")

# name (A3, or A3P for portrait), file suffix, width, height. Every frame has a
# 10 mm border and the same size of title block in its bottom right corner: the
# A4 landscape strip (277 x 28.8 mm) on landscape sheets, and the same boxes in
# two rows (190 x 57.6 mm) on portrait ones, so it fits A4 portrait. The rest
# of the sheet is drawing area.
SHEETS = [("A4", "", 297, 210), ("A3", "", 420, 297), ("A2", "", 594, 420),
          ("A1", "", 841, 594), ("A0", "", 1189, 841),
          ("A4P", " Portrait", 210, 297), ("A3P", " Portrait", 297, 420), ("A2P", " Portrait", 420, 594),
          ("A1P", " Portrait", 594, 841), ("A0P", " Portrait", 841, 1189)]
BORDER = 10.0
K = 0.8                 # scales the title block and its text (the A4 size)
STRIP = 36.0            # title strip height at k = 1
TB_LANDSCAPE = (277.0, STRIP * K)
TB_PORTRAIT = (190.0, 2 * STRIP * K)


def frame(c, name, suffix, W, H):
    c.tool("new_drawing", metric=True)
    c.ex("lisp", code='(setvar "insunits" 4) (setvar "clayer" "0") "ok"')
    c.ex("style", name="Mini_Signals_Arial", font="arial.ttf", current=True)
    c.ex("style", name="Mini_Signals_Arial_Bold", font="arialbd.ttf", current=False)
    heavy, light = [], []
    k, m = K, BORDER

    def handles(r):
        if isinstance(r, dict):
            return r.get("handles") or ([r["handle"]] if "handle" in r else [])
        return []

    def line(x1, y1, x2, y2, h=False):
        r = c.ex("line", points=[[x1, y1], [x2, y2]])
        (heavy if h else light).extend(handles(r))

    def label(x, y, s):
        c.ex("text", at=[x, y], text=s, height=round(1.8 * k, 3))

    def attr(tag, x, y, ht, default="", bold=False):
        c.ex("attdef", tag=tag, prompt=tag.title(), default=default, at=[x, y], height=round(ht, 3),
             style="Mini_Signals_Arial_Bold" if bold else "Mini_Signals_Arial")

    pad, lab = 1.2 * k, 2.8 * k                     # label inset from the cell's left and top
    ht = STRIP * k                                  # height of one band of the title block

    def company(a, b, y0):
        ys = y0 + ht
        ym = y0 + ht * 0.55
        line(a, ym, b, ym)
        attr("COMPANY", a + pad, ym + 0.35 * (ys - ym), 4.0 * k, "COMPANY NAME", bold=True)
        label(a + pad, ym - lab, "CLIENT")
        attr("CLIENT", a + pad, y0 + 3.0 * k, 3.0 * k)

    def project(a, b, y0):
        ys = y0 + ht
        ym = y0 + ht * 0.62
        line(a, ym, b, ym)
        label(a + pad, ys - lab, "PROJECT")
        attr("PROJECT", a + pad, ym + 2.5 * k, 3.2 * k)
        label(a + pad, ym - lab, "DRAWING TITLE")
        attr("TITLE1", a + pad, ym - lab - 5.5 * k, 3.6 * k, bold=True)
        attr("TITLE2", a + pad, ym - lab - 11.0 * k, 3.6 * k, bold=True)

    def revisions(a, b, y0):
        ys = y0 + ht
        rh = ht / 5.0
        for i in range(1, 5):
            line(a, ys - i * rh, b, ys - i * rh)
        w = b - a
        for f in (0.12, 0.70, 0.82):
            line(a + f * w, y0, a + f * w, ys)
        ty = ys - rh + (rh - 1.8 * k) / 2
        for f, s in ((0.0, "REV"), (0.12, "DESCRIPTION"), (0.70, "BY"), (0.82, "DATE")):
            label(a + f * w + pad, ty, s)

    def details(a, b, y0):
        """scale | size, drawn | date, checked | approved, drawing no. | rev"""
        ys = y0 + ht
        rh = ht / 4.0
        for i in range(1, 4):
            line(a, y0 + i * rh, b, y0 + i * rh)
        xm = a + (b - a) * 0.5
        xr = a + (b - a) * 0.78
        line(xm, y0 + rh, xm, ys)
        line(xr, y0, xr, y0 + rh)
        cells = [(3, a, "SCALE", "SCALE", ""), (3, xm, "SIZE", "SIZE", name.rstrip("P")),
                 (2, a, "DRAWN", "DRAWN", ""), (2, xm, "DATE", "DATE", ""),
                 (1, a, "CHECKED", "CHECKED", ""), (1, xm, "APPROVED", "APPROVED", "")]
        for row, cx, lb, tag, dflt in cells:
            top = y0 + (row + 1) * rh
            label(cx + pad, top - lab, lb)
            attr(tag, cx + pad, y0 + row * rh + 1.6 * k, 2.8 * k, dflt)
        label(a + pad, y0 + rh - lab, "DRAWING No.")
        attr("DWGNO", a + pad, y0 + 1.6 * k, 3.2 * k, bold=True)
        label(xr + pad, y0 + rh - lab, "REV")
        attr("REV", xr + pad, y0 + 1.6 * k, 3.2 * k, "-", bold=True)

    x0, y0, x1, y1 = m, m, W - m, H - m
    portrait = name.endswith("P")
    tw, th = TB_PORTRAIT if portrait else TB_LANDSCAPE
    bx = x1 - tw                                    # left edge of the title block
    ys = y0 + th                                    # top of the title block
    for a in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0), (bx, ys, x1, ys)):
        line(*a, h=True)
    if bx > x0 + 0.01:
        line(bx, y0, bx, ys, h=True)
    if portrait:
        # top band: company and client | project and title; bottom band: revisions | details
        xa = bx + 0.40 * tw
        xb = bx + 0.50 * tw
        ym = y0 + ht
        line(bx, ym, x1, ym, h=True)
        line(xa, ym, xa, ys, h=True)
        line(xb, y0, xb, ym, h=True)
        company(bx, xa, ym)
        project(xa, x1, ym)
        revisions(bx, xb, y0)
        details(xb, x1, y0)
    else:
        xs = [bx]
        for f in (0.20, 0.32, 0.22, 0.26):
            xs.append(xs[-1] + f * tw)
        xs[-1] = x1
        for x in xs[1:-1]:
            line(x, y0, x, ys, h=True)
        company(xs[0], xs[1], y0)
        project(xs[1], xs[2], y0)
        revisions(xs[2], xs[3], y0)
        details(xs[3], xs[4], y0)

    if heavy:
        c.ex("properties.set", handles=heavy, lineweight=0.5)
    if light:
        c.ex("properties.set", handles=light, lineweight=0.25)
    path = os.path.join(OUT, "MS Frame %s%s.dwg" % (name.rstrip("P"), suffix))
    c.ex("saveas", path=path)
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    c = CC()
    for s in SHEETS:
        print(frame(c, *s))


if __name__ == "__main__":
    main()
