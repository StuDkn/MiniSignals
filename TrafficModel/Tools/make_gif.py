"""Draws docs/simulation.gif, one cycle at the first of the two linked sample junctions in make_links.py (needs Pillow; only needed when the
animation's look changes).   python3 Tools/make_gif.py [file]"""
import multiprocessing, os, sys
from PIL import Image
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE, os.path.join(HERE, "Tools")]
import scene, signals as G, sim, video
from make_links import linked

CYCLE, START, SPEED, RATE, SIZE, COLOURS, WIDE = 90, 270, 3, 10, (800, 450), 128, 136       # seconds, seconds, times real speed, pictures a second; metres across


def job():
    m = linked(cycle=CYCLE)
    m.get("J1")["anim"] = {"mix": {"van": 12, "bus": 4, "hgv": 6}}
    js = [j["id"] for j in m.kind("junc")]
    look = scene.scene(G.Net(m), js)
    view = video.W / (WIDE * m.S), 8 * m.S, 0.0                   # a little towards the next junction, whose traffic comes in from the right
    return {"g": sim.run(m, js[0], (START + CYCLE) / 60 + 1), "scene": look, "view": view, "S": m.S, "title": "Sample junction, %d times real speed" % SPEED, "title2": False}


def picture(t):
    f = picture.film
    p = video.Picture(scene.GRASS)
    p.y[:], p.u[:], p.v[:] = f.base.y, f.base.u, f.base.v
    f.draw(p, t)
    size, half = (video.W, video.H), (video.W // 2, video.H // 2)
    y, u, v = (Image.frombytes("L", s, bytes(d)) for s, d in ((size, p.y), (half, p.u), (half, p.v)))
    y, u, v = (i.resize(SIZE, Image.LANCZOS).convert("F") for i in (y, u, v))
    y, u, v = ([(a - z) / k for a in i.getdata()] for i, z, k in ((y, 16, 219), (u, 128, 224), (v, 128, 224)))      # video levels (BT.709) back to colours
    out = Image.new("RGB", SIZE)
    clip = lambda x: 0 if x < 0 else 255 if x > 1 else int(x * 255 + 0.5)
    out.putdata([(clip(a + 1.5748 * c), clip(a - 0.18732 * b - 0.46812 * c), clip(a + 1.8556 * b)) for a, b, c in zip(y, u, v)])
    return out


def ready(d): picture.film = video.Film(d)


if __name__ == "__main__":
    file = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "docs", "simulation.gif")
    ts = [START + i * SPEED / RATE for i in range(int(CYCLE * RATE / SPEED))]
    with multiprocessing.Pool(min(8, os.cpu_count() or 1), ready, (job(),)) as pool:
        ps = pool.map(picture, ts, 4)
    some = Image.new("RGB", (SIZE[0], SIZE[1] * 6))              # one set of colours for them all, so that nothing flickers
    for i in range(6):
        some.paste(ps[i * len(ps) // 6], (0, i * SIZE[1]))
    keep = [*scene.LAMP.values(), "#ffffff", *(c for k in scene.PAINT.values() for c in k), *scene.COATS]          # small, but they matter
    keep = [int(c[i:i + 2], 16) for c in dict.fromkeys(keep) for i in (1, 3, 5)]
    few = Image.new("P", (1, 1))
    few.putpalette(some.quantize(COLOURS - len(keep) // 3, Image.MEDIANCUT).getpalette()[:3 * COLOURS - len(keep)] + keep)
    ps = [p.quantize(palette=few, dither=Image.NONE) for p in ps]
    ps[0].save(file, save_all=True, append_images=ps[1:], duration=1000 // RATE, loop=0, optimize=False, disposal=1)
    print("%d pictures, %.1f MB: %s" % (len(ps), os.path.getsize(file) / 1e6, file))
