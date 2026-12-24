"""Checks the video file: its boxes, its pictures, and (with mpv installed) that another program decodes the very
same pixels.   python3 Tools/test_video.py"""
import os, shutil, struct, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import signals as G, scene, sim, video, test_sim


def boxes(d, a=0, b=None):
    out = []
    while a < (len(d) if b is None else b):
        n, name = struct.unpack(">I4s", d[a:a + 8]); h = 8
        if n == 1: n, h = struct.unpack(">Q", d[a + 8:a + 16])[0], 16
        out.append((name.decode(), a + h, a + n)); a += n
    return out


if __name__ == "__main__":
    m = next(test_sim.cases())[1]
    m.get("J1")["anim"] = {"mix": {"van": 12, "bus": 6, "hgv": 10}, "ramp": [50, 5], "every": {"D": 2}}
    net = G.Net(m); g = sim.run(m, "J1", 5); look = scene.scene(net, "J1"); b = look["box"]
    look["under"] = [("fill", [(0, 9000), (4000, 9000), (4000, 12000), (0, 12000)], "#ff7f00"), ("hole", [(1000, 10000), (2000, 10000), (2000, 11000)]), ("line", [(-40000, 8000), (40000, 8000)], "#00ff00", 0), ("line", [(-3000, -20000), (-3000, -30000)], "#ffffff", 200)]
    view = (min(video.W / (b[2] - b[0]), video.H / (b[3] - b[1])) * 1.3, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2 + 10)
    d = tempfile.mkdtemp()
    try:
        f, said = os.path.join(d, "a.mp4"), []
        assert video.export(f, g, look, view, m.S, 0, 60, 5, "Tëst", say=lambda n, of: said.append((n, of)))
        data = open(f, "rb").read(); top = boxes(data)
        assert [t[0] for t in top] == ["ftyp", "moov", "mdat"] and top[-1][2] == len(data) and said[-1] == (300, 300), (top, said[-1])
        assert not video.export(f + "x", g, look, view, m.S, 0, 60, 5, stop=lambda: True) and not os.path.exists(f + "x")
        print("%.1f MB for 12 seconds" % (len(data) / 1e6))
        mpv = shutil.which("mpv")
        if mpv:
            raw = os.path.join(d, "raw")
            subprocess.run([mpv, "--no-config", "--hwdec=no", "--ao=null", "--of=rawvideo", "--ovc=rawvideo", "--o=" + raw, f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=50)
            n = video.W * video.H * 3 // 2
            assert os.path.getsize(raw) == 300 * n, os.path.getsize(raw) / n
            film = video.Film({"g": g, "scene": look, "view": view, "S": m.S, "t0": 0, "speed": 5, "frames": 300, "title": "Tëst", "title2": True})
            with open(raw, "rb") as r:
                for i in (0, 1, 2, 3, 40, 111, 200, 249, 250, 251, 299):
                    p = video.Picture(scene.GRASS); p.y[:], p.u[:], p.v[:] = film.base.y, film.base.u, film.base.v
                    film.draw(p, i * 5 / 25.0); r.seek(i * n)
                    assert r.read(n) == bytes(p.y + p.u + p.v), "picture %d is not the same" % i
            print("11 pictures decoded by mpv, every pixel the same")
        else:
            print("mpv is not installed, so the pictures were not decoded")
    finally:
        shutil.rmtree(d)
    print("video checks passed")
