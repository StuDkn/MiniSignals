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


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "Icons"), exist_ok=True)
    for n, f in (("forms", forms), ("fill", fill), ("one", one), ("again", again), ("open", opened)):
        pic(n, f)
    ribbon = os.path.join(os.path.dirname(HERE), "Icons")
    if os.path.isdir(ribbon):
        with Image.open(os.path.join(ribbon, "MSTRAFFICMODEL.png")) as im:
            n = im.size[0]
        pic("MSCONTROLLERFORMS", fill, n, ribbon)
