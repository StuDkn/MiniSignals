"""Draws the button pictures into Icons/, and the ribbon's (needs Pillow; only needed when a picture changes)."""
import os
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K, W, D, G, T, Y, B = 8, "#ffffff", "#15181c", "#3cbe50", "#28b4b4", "#ffd600", "#4696f0"


def pic(name, paint, n=48, out=os.path.join(HERE, "Icons")):
    im = Image.new("RGBA", (48 * K, 48 * K), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    def poly(pts, col): d.polygon([(x * K, y * K) for x, y in pts], fill=col)
    def rect(a, b, c, e, col): poly([(a, b), (c, b), (c, e), (a, e)], col)
    def line(pts, col, w=2): d.line([(x * K, y * K) for x, y in pts], fill=col, width=int(w * K), joint="curve")
    paint(poly, rect, line, d)
    im.resize((n, n), Image.LANCZOS).save(os.path.join(out, name + ".png"))


def sheet(poly, rect, line, x=8, y=3, w=28, h=40, full=False):
    rect(x - 1, y - 1, x + w + 1, y + h + 1, D)
    rect(x, y, x + w, y + h, W)
    rect(x, y, x + w, y + 7, T)
    for i in range(4):
        for k in range(3):
            a, b = x + 3 + k * 8, y + 11 + i * 7
            rect(a, b, a + 6, b + 4.5, G if full and (i + k) % 3 != 1 else "#c9d0d8")


def pencil(poly):
    poly([(24, 36), (39, 17), (45, 22), (30, 41), (22, 44)], D)
    poly([(26, 36.5), (39.3, 19.3), (43, 22.3), (29.6, 39.4)], Y)
    poly([(26, 36.5), (29.6, 39.4), (23.8, 42)], "#f3d9b0")


def forms(p, r, l, d): sheet(p, r, l); d.ellipse([26 * K, 24 * K, 40 * K, 38 * K], outline=D, width=5 * K); d.ellipse([27 * K, 25 * K, 39 * K, 37 * K], outline=B, width=3 * K); l([(38, 36), (45, 44)], B, 4)
def fill(p, r, l, d): sheet(p, r, l, full=True); pencil(p)
def one(p, r, l, d): sheet(p, r, l); r(9, 16, 35, 24, D); r(10, 17, 34, 23, G); pencil(p)
def again(p, r, l, d): d.arc([9 * K, 9 * K, 39 * K, 39 * K], 300, 220, fill=T, width=5 * K); p([(24, 3), (38, 10), (25, 19)], T)
def opened(p, r, l, d): sheet(p, r, l, full=True); p([(24, 26), (24, 32), (34, 32), (34, 38), (46, 29), (34, 20), (34, 26)], D); p([(25, 27), (25, 31), (35, 31), (35, 35.6), (44.2, 29), (35, 22.4), (35, 27)], B)



def roads(r, c="#8b929c"): r(4, 19, 44, 29, c); r(19, 4, 29, 44, c)
def dashes(d, x0, y0, x1, y1, col, n=4):
    for a, b, c, e in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        for i in range(n):
            q = lambda t: ((a + (c - a) * t) * K, (b + (e - b) * t) * K)
            d.line([q(i / n), q((i + 0.6) / n)], fill=col, width=3 * K)


def area(p, r, l, d):
    roads(r)
    dashes(d, 8, 8, 36, 34, Y)
    p([(33, 31), (33, 46), (37, 42.5), (39.5, 47), (42.5, 45.5), (40, 41), (45, 40.5)], D)
    p([(34.5, 34), (34.5, 43), (37.4, 40.4), (40, 45), (40.8, 44.6), (38.4, 40), (42, 39.6)], W)


def auto(p, r, l, d):
    roads(r)
    for x, y in ((14, 14), (34, 14), (14, 34), (34, 34)):
        d.ellipse([(x - 4) * K, (y - 4) * K, (x + 4) * K, (y + 4) * K], fill=G, outline=D, width=K)
    dashes(d, 4, 4, 44, 44, T, 5)


def stop(p, r, l, d): l([(13, 13), (35, 35)], "#e5534b", 6); l([(35, 13), (13, 35)], "#e5534b", 6)


def usual(p, r, l, d):
    sheet(p, r, l)
    r(9, 14, 35, 40, W)
    for y, x in ((18, 28), (26, 16), (34, 24)):                # sliders
        r(11, y - 1, 33, y + 1, "#8b929c")
        d.ellipse([(x - 3.6) * K, (y - 3.6) * K, (x + 3.6) * K, (y + 3.6) * K], fill=G, outline=D, width=K)


def new(p, r, l, d): r(19, 7, 29, 41, D); r(7, 19, 41, 29, D); r(20.5, 8.5, 27.5, 39.5, G); r(8.5, 20.5, 39.5, 27.5, G)


def delete(p, r, l, d):
    r(18, 5, 30, 10, D); r(9, 9, 39, 15, D); r(10.5, 10.5, 37.5, 13.5, W)
    p([(11, 16), (37, 16), (34, 44), (14, 44)], D); p([(13, 18), (35, 18), (32.5, 42), (15.5, 42)], W)
    for x in (19, 24, 29):
        r(x - 1, 21, x + 1, 39, "#e5534b")


def sort(p, r, l, d):
    d.ellipse([5 * K, 11 * K, 31 * K, 37 * K], fill=W, outline=D, width=3 * K)
    l([(18, 16), (18, 24), (24, 28)], D, 2.5)
    r(36, 8, 42, 32, D); p([(31, 30), (47, 30), (39, 43)], D); r(37.5, 9.5, 40.5, 32, G); p([(33.5, 31.5), (44.5, 31.5), (39, 40.5)], G)


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "Icons"), exist_ok=True)
    for n, f in (("forms", forms), ("fill", fill), ("one", one), ("again", again), ("open", opened), ("area", area), ("auto", auto), ("stop", stop), ("usual", usual), ("new", new), ("delete", delete), ("sort", sort)):
        pic(n, f)
    ribbon = os.path.join(os.path.dirname(HERE), "Icons")
    if os.path.isdir(ribbon):
        with Image.open(os.path.join(ribbon, "MSTRAFFICMODEL.png")) as im:
            n = im.size[0]
        pic("MSCONTROLLERFORMS", fill, n, ribbon)
