"""Writes the animation as an MP4 video, with nothing but Python: no other program has to be installed.

The picture is H.264 at its simplest. A square of 16 pixels that has not changed is skipped, one that is bare road
again is copied from the first picture of its group, one plain colour is guessed from its neighbours, and one with
something new in it is stored as it is. Each group
of pictures stands on its own, so several processes share the work. If ffmpeg is installed it is used afterwards, to
make the file smaller.
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import zlib

import scene
import sim

W, H, FPS = 1280, 720, 25
GROUP = 250                        # pictures in a group: 10 seconds
MW, MH = W // 16, H // 16
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HERE = os.path.dirname(os.path.abspath(__file__))


# ---- the picture ------------------------------------------------------------
def yuv(c):
    """A #rrggbb colour as video levels (BT.709)."""
    r, g, b = (int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return int(round(16 + 219 * y)), int(round(128 + 224 * (b - y) / 1.8556)), int(round(128 + 224 * (r - y) / 1.5748))


def fill(planes, w, h, pts, values):
    """Fill a shape on planes of the same size, with smooth edges. Returns the box it touched."""
    n = len(pts)
    lo, hi = max(int(math.floor(min(p[1] for p in pts))), 0), min(int(math.ceil(max(p[1] for p in pts))), h)
    sides = []
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        if y0 != y1:
            sides.append((y0, y1, x0, (x1 - x0) / (y1 - y0)) if y0 < y1 else (y1, y0, x1, (x0 - x1) / (y0 - y1)))
    for y in range(lo, hi):
        spans = []
        for q in (0.125, 0.375, 0.625, 0.875):
            t = y + q
            xs = sorted([x + (t - a) * k for a, b, x, k in sides if a <= t < b])
            for a, b in zip(xs[::2], xs[1::2]):
                a, b = max(a, 0.0), min(b, w)
                if b > a:
                    spans.append((a, b))
        if not spans:
            continue
        row = y * w
        a, b = int(min(s[0] for s in spans)), min(int(max(s[1] for s in spans)) + 1, w)
        p, q = int(max(s[0] for s in spans)) + 1, int(min(s[1] for s in spans))      # between these it is all covered
        if len(spans) != 4 or q <= p:
            p = q = b
        for x in (*range(a, min(p, b)), *range(max(q, p), b)):
            k = sum(min(s[1], x + 1) - max(s[0], x) for s in spans if s[0] < x + 1 and s[1] > x) / 4.0
            if k > 0:
                for d, v in zip(planes, values):
                    d[row + x] += int(round((v - d[row + x]) * min(k, 1.0)))
        if q > p:
            for d, v in zip(planes, values):
                d[row + p:row + q] = bytes((v,)) * (q - p)


class Picture:
    def __init__(self, colour):
        y, u, v = yuv(colour)
        self.y, self.u, self.v = bytearray([y]) * (W * H), bytearray([u]) * (W * H // 4), bytearray([v]) * (W * H // 4)
        self.touched = set()

    def shape(self, pts, colour):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        if x1 <= 0 or y1 <= 0 or x0 >= W or y0 >= H:
            return
        y, u, v = yuv(colour) if isinstance(colour, str) else colour
        fill((self.y,), W, H, pts, (y,))
        fill((self.u, self.v), W // 2, H // 2, [(a / 2.0, b / 2.0) for a, b in pts], (u, v))
        self.touch(x0, y0, x1, y1)

    def touch(self, x0, y0, x1, y1):
        for j in range(max(int(y0 - 1) >> 4, 0), min(int(y1 + 1) >> 4, MH - 1) + 1):
            for i in range(max(int(x0 - 1) >> 4, 0), min(int(x1 + 1) >> 4, MW - 1) + 1):
                self.touched.add(j * MW + i)

    def line(self, pts, colour, width, dash=None):
        s, on = 0.0, True
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            d = math.hypot(x1 - x0, y1 - y0)
            if d < 1e-9:
                continue
            ux, uy = (x1 - x0) / d, (y1 - y0) / d
            nx, ny = -uy * width / 2, ux * width / 2
            a = 0.0
            while a < d:
                b = d if not dash else min(d, a + (dash[0] if on else dash[1]) - s)
                if on:
                    p, q = (x0 + ux * a, y0 + uy * a), (x0 + ux * b, y0 + uy * b)
                    self.shape([(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny), (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)], colour)
                if dash:
                    s += b - a
                    if s >= (dash[0] if on else dash[1]) - 1e-9:
                        s, on = 0.0, not on
                a = b

    def words(self, letters, size, x, y, s, colour, middle=False):
        """Letters over whatever is there; returns where they end."""
        table, data = letters
        level = yuv(colour)[0]
        s = [size + c if size + c in table else size + "?" for c in s]
        x, y = int(x - (sum(table[c][0] for c in s) / 2 if middle else 0)), int(y)
        start = x
        for c in s:
            go, w, h, at = table[c]
            for j in range(h):
                if not 0 <= y + j < H:
                    continue
                row = data[at + j * w:at + j * w + w]
                if any(row):
                    for i, a in enumerate(row):
                        if a and 0 <= x + i - 1 < W:
                            k = (y + j) * W + x + i - 1
                            self.y[k] += (level - self.y[k]) * a // 255
            x += go
        if s:
            self.touch(start, y, x, y + table[s[0]][2])
        return x

    def square(self, n):
        """One 16 pixel square, as it is stored."""
        x, y = n % MW * 16, n // MW * 16
        c = y // 2 * (W // 2) + x // 2
        Y, U, V, w = self.y, self.u, self.v, W // 2
        return b"".join([Y[k:k + 16] for k in range(y * W + x, (y + 16) * W + x, W)] +
                        [U[k:k + 8] for k in range(c, c + 8 * w, w)] + [V[k:k + 8] for k in range(c, c + 8 * w, w)])

    def restore(self, n, other):
        x, y = n % MW * 16, n // MW * 16
        for k in range(y * W + x, (y + 16) * W + x, W):
            self.y[k:k + 16] = other.y[k:k + 16]
        w = W // 2
        c = y // 2 * w + x // 2
        for k in range(c, c + 8 * w, w):
            self.u[k:k + 8] = other.u[k:k + 8]
            self.v[k:k + 8] = other.v[k:k + 8]


def read_letters():
    with open(os.path.join(HERE, "letters.dat"), "rb") as f:
        d = zlib.decompress(f.read())
    n = int.from_bytes(d[:4], "big")
    return json.loads(d[4:4 + n]), d[4 + n:]


# ---- H.264 ------------------------------------------------------------------
class Bits:
    def __init__(self):
        self.out, self.a, self.n = bytearray(), 0, 0

    def u(self, v, n):
        self.a, self.n = self.a << n | v, self.n + n
        while self.n >= 8:
            self.n -= 8
            self.out.append(self.a >> self.n & 255)
        self.a &= (1 << self.n) - 1

    def ue(self, v):
        n = (v + 1).bit_length()
        self.u(v + 1, 2 * n - 1)

    def raw(self, b):
        """Whole bytes, after filling up the last one with noughts."""
        if self.n:
            self.u(0, 8 - self.n)
        self.out += b

    def nal(self, kind):
        self.u(1, 1)
        self.raw(b"")
        return bytes([kind]) + re.sub(rb"\x00\x00(?=[\x00-\x03])", b"\x00\x00\x03", bytes(self.out))


def parameters():
    """The two headers that describe the whole video."""
    s = Bits()
    for v, n in ((66, 8), (0xC0, 8), (40, 8)):
        s.u(v, n)
    s.ue(0); s.ue(4); s.ue(2); s.ue(2); s.u(0, 1)                  # 8 bit frame numbers; shown in order; two pictures kept
    s.ue(MW - 1); s.ue(MH - 1); s.u(1, 1); s.u(1, 1); s.u(0, 1); s.u(1, 1)
    s.u(0, 2); s.u(1, 1); s.u(5, 3); s.u(0, 1); s.u(1, 1)           # the colours are BT.709
    s.u(1, 8); s.u(1, 8); s.u(1, 8); s.u(0, 1)
    s.u(1, 1); s.u(1, 32); s.u(2 * FPS, 32); s.u(1, 1); s.u(0, 3)   # a steady rate
    s.u(1, 1); s.u(1, 1)
    for v in (0, 0, 0, 0, 0, 2):
        s.ue(v)
    p = Bits()
    p.ue(0); p.ue(0); p.u(0, 2); p.ue(0); p.ue(0); p.ue(0); p.u(0, 3); p.ue(0); p.ue(0); p.ue(0); p.u(1, 1); p.u(0, 2)
    return s.nal(0x67), p.nal(0x68)


def plain(pic, n):
    """Whether a square is all one colour and so are the edges of its neighbours above and to the left, so that it
    can be guessed from them exactly."""
    i, j = n % MW, n // MW
    if n == 0:
        return False
    for d, w, z in ((pic.y, W, 16), (pic.u, W // 2, 8), (pic.v, W // 2, 8)):
        k = j * z * w + i * z
        want = d[k:k + 1] * z
        if j and d[k - w:k - w + z] != want or any(d[q:q + z] != want for q in range(k, k + z * w, w)) or \
                i and any(d[q - 1] != want[0] for q in range(k, k + z * w, w)):
            return False
    return True


def square(b, pic, n, stored, base):
    """Write one new square: as a guess from its neighbours if that is exact, else as it is. stored: those written as they are."""
    if plain(pic, n):
        b.ue(base + 3); b.ue(0); b.ue(0)
        near = [16 if q in stored else 0 for q, ok in ((n - 1, n % MW), (n - MW, n >= MW)) if ok]
        b.u(*((3, 6) if (sum(near) + 1) // len(near) >= 8 else (1, 1)))      # nothing to add; how that is said depends on the neighbours
    else:
        b.ue(base + 25)
        b.raw(pic.square(n))
        stored.add(n)


def first(pic, group):
    """A picture that needs no other, kept for the whole of its group."""
    b = Bits()
    b.ue(0); b.ue(7); b.ue(0); b.u(0, 8); b.ue(group % 2); b.u(0, 1); b.u(1, 1); b.ue(0); b.ue(1)
    stored = set()
    for n in range(MW * MH):
        square(b, pic, n, stored, 0)
    return b.nal(0x65)


def later(pic, changes, number):
    """A picture made from the one before. changes: {square: whether it can be copied from the group's first picture}"""
    b = Bits()
    b.ue(0); b.ue(5); b.ue(0); b.u(number, 8)
    b.u(1, 1); b.ue(1 if number > 1 else 0); b.u(0, 1); b.u(0, 1); b.ue(0); b.ue(1)
    last, stored = -1, set()
    for n in sorted(changes):
        b.ue(n - last - 1)
        last = n
        if changes[n]:
            b.ue(0); b.u(0, 1); b.ue(0); b.ue(0); b.ue(0)           # whole square, from the first picture, not moved, nothing added
        else:
            square(b, pic, n, stored, 5)
    if last < MW * MH - 1:
        b.ue(MW * MH - 1 - last)
    return b.nal(0x41)


# ---- drawing it -------------------------------------------------------------
class Film:
    def __init__(self, d):
        self.d, self.g, self.s = d, d["g"], d["scene"]
        self.S, self.letters = d["S"], read_letters()
        k, cx, cy = d["view"]
        self.k = k
        self.P = lambda p: (W / 2 + (p[0] - cx) * k, H / 2 - (p[1] - cy) * k)
        self.tracks = {i: sim.Track(x["pts"], x["zero"], self.S) for i, x in self.g["routes"].items()}
        self.paint = {}
        p, s, F = Picture(scene.GRASS), self.s, lambda pts: [self.P(q) for q in pts]
        for path, wide in s["roads"]:
            q = F(path)
            p.line(q, scene.ROAD, wide * k)
            for x, y in q:
                p.shape([(x + wide * k / 2 * math.cos(a * math.pi / 10), y + wide * k / 2 * math.sin(a * math.pi / 10)) for a in range(20)], scene.ROAD)
        for q in s["fills"]:
            p.shape(F(q), scene.ROAD)
        for q, c, dash in s["lines"]:
            p.line(F(q), c, 1.4, (7, 6) if dash else None)
        for what, q, *how in s["under"]:
            if what == "line":
                p.line(F(q), how[0], max(1.3, how[1] * k))
            else:
                p.shape(F(q), how[0] if what == "fill" else scene.ROAD)
        for q, _, w, off in s["names"]:                          # these are level, so set further off a road going up the picture
            x, y = self.P(q)
            x += off[0] * sum(self.letters[0].get("small" + c, (9,))[0] for c in w) / 2
            p.words(self.letters, "small", x, y - 9, w, scene.NAME, True)
        end = p.words(self.letters, "small", 16, H - 26, "Illustration only: random arrivals, not the calculated results", "#8f9aa6")
        if d["title"]:
            p.words(self.letters, "small", max(end + 40, W - 16 - 9 * len(d["title"])), H - 26, d["title"], "#d5dae0")
        self.base = p

    def colour(self, c):
        if c not in self.paint:
            self.paint[c] = yuv(c)
        return self.paint[c]

    def draw(self, p, t):
        g, P = self.g, self.P
        state = {r: sim.light(on, g["cyc"][r], t) if on is not None else None for r, on in g["on"].items()}
        for r, q in self.s["lamps"].items():
            p.shape([P(x) for x in q], self.colour(scene.LAMP[state[r]] if state.get(r) else scene.MARK))
        for ph, sides in self.s["walks"]:
            for q in sides:
                p.line([P(x) for x in q], self.colour(scene.walking(g, ph, t)), 2.2, (3, 4))
        for q, log, _ in self.s.get("det", ()):
            q = [P(x) for x in q]
            p.line(q + q[:1], self.colour(scene.HIT if scene.seen(log, t) else scene.LOOP), 1.6)
        for car in g["cars"]:
            x = scene.where(g, car, t)
            if x is None:
                continue
            a = P(self.tracks[car[1]].point(x))
            if -20 * self.S * self.k < a[0] < W + 20 * self.S * self.k and -20 * self.S * self.k < a[1] < H + 20 * self.S * self.k:
                for pts, c in scene.vehicle(self.tracks[car[1]], x, car[4], car[0]):
                    p.shape([P(q) for q in pts], self.colour(c))
        for body in scene.people(g, self.S, t, 6 / self.k):
            for pts, c in body:
                p.shape([P(q) for q in pts], self.colour(c))
        low = 92 if self.d["title2"] else 74
        words = scene.stage_words(g, t, self.d.get("only"))
        say, colour = scene.control_words(g, self.d.get("only"))
        long = lambda s: sum(self.letters[0].get("small" + c, (9,))[0] for c in s)
        wide = max(304, 40 + long(words), 130 + long(say))
        p.shape([(14, 14), (wide, 14), (wide, low), (14, low)], self.colour("#15181d"))
        p.words(self.letters, "big", 24, 18, "%d:%02d" % divmod(int(t), 60), "#ffffff")
        p.words(self.letters, "small", 114, 25, say, "#ffffff")
        p.words(self.letters, "small", 24, 50, words, "#c4cad2")
        if self.d["title2"]:
            p.words(self.letters, "small", 24, 69, scene.level_words(g, t), "#c4cad2")

    def group(self, k, say=lambda: None):
        """One group of pictures, as [bytes]."""
        d, out = self.d, []
        p = Picture(scene.GRASS)
        for a, b in ((p.y, self.base.y), (p.u, self.base.u), (p.v, self.base.v)):
            a[:] = b
        old, was, dirty = {}, set(), set()
        for i in range(k * GROUP, min((k + 1) * GROUP, d["frames"])):
            for n in was:
                p.restore(n, self.base)
            p.touched = set()
            self.draw(p, d["t0"] + i * d["speed"] / float(FPS))
            now = p.touched
            if i == k * GROUP:
                out.append(first(p, k))
                dirty = set(now)                                 # squares whose first picture is not the bare road
                old = {n: p.square(n) for n in now}
            else:
                ch = {n: n not in dirty and i > k * GROUP + 1 for n in was - now}      # the second has only the first to go by
                for n in now:
                    q = p.square(n)
                    if old.get(n) != q:
                        ch[n], old[n] = False, q
                for n in was - now:
                    old.pop(n, None)
                out.append(later(p, ch, i - k * GROUP))
            was = now
            say()
        return out



# ---- the file ---------------------------------------------------------------
def box(name, *parts): return struct.pack(">I", 8 + sum(map(len, parts))) + name + b"".join(parts)


def mp4(path, groups, frames):
    """groups: files holding each group's pictures, with their sizes."""
    sizes = [n for _, ns in groups for n in ns]
    sps, pps = parameters()
    full = lambda name, v, *p: box(name, struct.pack(">I", v), *p)
    grid = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    avcc = box(b"avcC", bytes([1, 66, 0xC0, 40, 0xFF, 0xE1]), struct.pack(">H", len(sps)), sps, b"\x01", struct.pack(">H", len(pps)), pps)
    entry = box(b"avc1", b"\0" * 6 + struct.pack(">H", 1) + b"\0" * 16 + struct.pack(">HHIIIH", W, H, 0x480000, 0x480000, 0, 1) + b"\0" * 32 +
                struct.pack(">Hh", 24, -1), avcc, box(b"colr", b"nclx" + struct.pack(">HHHB", 1, 1, 1, 0)))
    chunks = []
    for i, (_, ns) in enumerate(groups):
        if not chunks or chunks[-1][1] != len(ns):
            chunks.append((i + 1, len(ns)))
    starts, at = [], 0
    for _, ns in groups:
        starts.append(at)
        at += sum(ns)
    def moov(base):
        stbl = box(b"stbl", full(b"stsd", 0, struct.pack(">I", 1), entry), full(b"stts", 0, struct.pack(">3I", 1, frames, 1)),
                   full(b"stss", 0, struct.pack(">I", len(groups)), *[struct.pack(">I", i * GROUP + 1) for i in range(len(groups))]),
                   full(b"stsc", 0, struct.pack(">I", len(chunks)), *[struct.pack(">3I", a, n, 1) for a, n in chunks]),
                   full(b"stsz", 0, struct.pack(">II", 0, len(sizes)), struct.pack(">%dI" % len(sizes), *sizes)),
                   full(b"co64", 0, struct.pack(">I", len(starts)), *[struct.pack(">Q", base + s) for s in starts]))
        minf = box(b"minf", full(b"vmhd", 1, b"\0" * 8), box(b"dinf", full(b"dref", 0, struct.pack(">I", 1), full(b"url ", 1))), stbl)
        mdia = box(b"mdia", full(b"mdhd", 0, struct.pack(">4IHH", 0, 0, FPS, frames, 0x55C4, 0)),
                   full(b"hdlr", 0, b"\0" * 4 + b"vide" + b"\0" * 12 + b"Video\0"), minf)
        tkhd = full(b"tkhd", 3, struct.pack(">5I", 0, 0, 1, 0, frames), b"\0" * 8, struct.pack(">4H", 0, 0, 0, 0), grid, struct.pack(">II", W << 16, H << 16))
        mvhd = full(b"mvhd", 0, struct.pack(">4I", 0, 0, FPS, frames), struct.pack(">IH", 0x10000, 0x100), b"\0" * 10, grid, b"\0" * 24, struct.pack(">I", 2))
        return box(b"moov", mvhd, box(b"trak", tkhd, mdia))
    ftyp = box(b"ftyp", b"isom", struct.pack(">I", 0x200), b"isomiso2avc1mp41")
    head = len(ftyp) + len(moov(0)) + 16
    with open(path, "wb") as f:
        f.write(ftyp + moov(head) + struct.pack(">I", 1) + b"mdat" + struct.pack(">Q", 16 + at))
        for name, _ in groups:
            with open(name, "rb") as q:
                shutil.copyfileobj(q, f)


def export(path, g, look, view, S, t0, t1, speed, title="", only=None, say=lambda done, of: None, stop=lambda: False):
    """Write t0 to t1 of an animation. look: scene.scene(); view: (pixels to a drawing unit, middle x, middle y).
    only: the junction whose stage is named, or None for all.
    say() hears how it is going. Returns True, or False when stop() ended it."""
    frames = max(int((t1 - t0) / speed * FPS), 1)
    groups = -(-frames // GROUP)
    folder = tempfile.mkdtemp(prefix="traffic_video_")
    ps, done = [], [0]
    try:
        job = os.path.join(folder, "job.json")
        with open(job, "w", encoding="utf-8") as f:
            json.dump({"g": g, "scene": look, "view": view, "S": S, "t0": t0, "speed": speed, "frames": frames, "title": title,
                       "only": only, "title2": bool(scene.level_words(g, 0))}, f)
        n = max(1, min(6, (os.cpu_count() or 2) // 2, groups))
        def listen(p):
            for _ in p.stdout:
                done[0] += 5
        for k in range(n):
            p = subprocess.Popen([sys.executable, os.path.abspath(__file__), folder, str(k), str(n)], stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, creationflags=NO_WINDOW)
            ps.append(p)
            threading.Thread(target=listen, args=(p,), daemon=True).start()
        while any(p.poll() is None for p in ps):
            if stop():
                return False
            say(min(done[0], frames), frames)
            try:
                next(p for p in ps if p.poll() is None).wait(0.2)
            except (subprocess.TimeoutExpired, StopIteration):
                pass
        for p in ps:
            if p.returncode:
                raise RuntimeError((p.stderr.read().strip().splitlines() or ["The video could not be drawn."])[-1])
        say(frames, frames)
        parts = []
        for k in range(groups):
            name = os.path.join(folder, "%d.h264" % k)
            with open(name + ".json") as f:
                parts.append((name, json.load(f)))
        made = os.path.join(folder, "made.mp4")
        mp4(made, parts, frames)
        tool = shutil.which("ffmpeg")
        if tool:
            small = os.path.join(folder, "small.mp4")
            p = subprocess.Popen([tool, "-v", "error", "-y", "-i", made, "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", small],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
            ps.append(p)
            while p.poll() is None:
                if stop():
                    return False
                try:
                    p.wait(0.2)
                except subprocess.TimeoutExpired:
                    pass
            if p.returncode == 0 and os.path.getsize(small):
                made = small
        if stop():
            return False
        shutil.copyfile(made, path)
        return True
    finally:
        for p in ps:
            if p.poll() is None:
                p.kill()
                p.wait()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    folder_, k_, n_ = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    with open(os.path.join(folder_, "job.json"), encoding="utf-8") as f_:
        film = Film(json.load(f_))
    count = [0]
    def said():
        count[0] += 1
        if count[0] % 5 == 0:
            print(".", flush=True)
    for g_ in range(k_, -(-film.d["frames"] // GROUP), n_):
        made_ = film.group(g_, said)
        name_ = os.path.join(folder_, "%d.h264" % g_)
        with open(name_, "wb") as f_:
            for b_ in made_:
                f_.write(struct.pack(">I", len(b_)) + b_)
        with open(name_ + ".json", "w") as f_:
            json.dump([len(b_) + 4 for b_ in made_], f_)
