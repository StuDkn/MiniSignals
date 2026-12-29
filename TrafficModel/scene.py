"""What the animation looks like, in drawing units: the road, the lights and the vehicles. The Animate window and the
video both draw from this, so they show the same thing."""
import bisect
import math

import model as M
import sim

GRASS, ROAD, EDGE, MARK, NAME = "#1c231d", "#3d434c", "#59616d", "#aab1bb", "#8f9aa6"
LOOP, HIT = "#6f8f94", "#4fe3ec"                                 # a detector, and one with something on it
LAMP = {"G": "#3cdc64", "A": "#ffb000", "R": "#ff4030", "RA": "#ff7a1a"}
GLASS = "#0f1318"
PAINT = {"car": ("#e9ecef", "#b9c0c8", "#14171c", "#7d8792", "#b3262a", "#1f4e9c", "#3f7fbf", "#e9ecef", "#5b6470", "#2f5d46", "#c9a227"),
         "van": ("#f2f4f6", "#f2f4f6", "#c9ced4", "#2f6db0", "#e8c21c"),
         "bus": ("#c8202a",),
         "hgv": ("#1f5fae", "#c0392b", "#2e8b57", "#d98c1f", "#6b4fa0")}
TRAILER = "#d5dae0"
COATS, HAIR = ("#ffd166", "#ff8c69", "#7fd6ff", "#c3f584", "#f4a6d7", "#f5f5f5"), "#2b1d14"


def scene(net, js):
    """What the junctions js look like: {"box", "boxes": {junction: its own}, "roads": [(path, width)], "fills", "lines": [(points, colour, dashed)], "lamps": {lane: quad},
    "walks": [((junction, phase), [line, line])], "names": [(point, angle, words, the way off the road)],
    "under": the layers of the drawing shown over the road, as backdrop.read() gives them}"""
    m = net.m
    S = m.S
    js = [js] if isinstance(js, str) else js
    out = {"boxes": {}, "roads": [], "fills": [], "lines": [], "lamps": {}, "walks": [], "names": [], "under": []}
    arms = [a for a in m.kind("arm") if a["j"] in js]
    for j in js:
        mine = [M.clean(a["pts"]) for a in arms if a["j"] == j]
        ends = [M.at(q, min(M.length(q), 65 * S))[0] for q in mine] + [q[0] for q in mine] or [tuple(m.get(j)["pos"])]
        out["boxes"][j] = [min(p[0] for p in ends) - 6 * S, min(p[1] for p in ends) - 6 * S, max(p[0] for p in ends) + 6 * S, max(p[1] for p in ends) + 6 * S]
    out["box"] = [f(b[i] for b in out["boxes"].values()) for i, f in enumerate((min, min, max, max))]
    for x in net.conns.values():                                 # the road the turns sweep over
        lane = net.lanes[x["c"]["a"]]
        if lane["j"] in js and lane["arm"]["dir"] == "in":
            out["roads"].append((x["path"], 3.6 * S))
        elif lane["j"] in js and net.lanes[x["c"]["b"]]["j"] in js:       # and the links from one junction to the next
            out["roads"].append((x["path"], lane["l"]["w"] * S))
    for a in arms:
        ax, sd = M.clean(a["pts"]), m.side(a)
        L = M.length(ax)
        for i, l in enumerate(a["lanes"]):
            o0, o1 = m.band(a, i)
            s0 = l["back"] * S
            s1 = min(s0 + l["short"] * S, L) if l["short"] else L
            part = M.cut(ax, min(s0, L * 0.9), s1)
            e0, e1 = M.offset(part, o0 * sd), M.offset(part, o1 * sd)
            for k in range(len(part) - 1):
                out["fills"].append([e0[k], e0[k + 1], e1[k + 1], e1[k]])
            if l["short"] and s1 < L - 1e-6:
                t = M.cut(ax, s1, min(s1 + 5 * l["w"] * S, L))
                inner, outer = (o1, o0) if l["feed"] == 1 else (o0, o1)
                out["fills"].append([M.offset(t, outer * sd)[0], M.offset(t, inner * sd)[-1], M.offset(t, inner * sd)[0]])
            out["lines"].append((e0, MARK, True) if i else (e0, EDGE, False))
            if i == len(a["lanes"]) - 1:
                out["lines"].append((e1, EDGE, False))
            if a["dir"] == "in" and not a.get("join"):
                q, u = M.at(ax, s0)
                n = M.left(u)
                c = [M.add(q, n, (o0 + 0.25) * sd), M.add(q, n, (o1 - 0.25) * sd)]
                out["lamps"]["%s.%d" % (a["id"], l["id"])] = [M.add(c[0], u, 0.28 * S), M.add(c[1], u, 0.28 * S), M.add(c[1], u, -0.28 * S), M.add(c[0], u, -0.28 * S)]
        if a["name"]:
            q, u = M.at(ax, min(L * 0.5, 34 * S))
            out["names"].append((M.add(q, M.left(u), (a["o0"] - 1.8) * sd), M.upright(math.atan2(u[1], u[0])), a["name"], [v * -sd / S for v in M.left(u)]))
    for p in m.kind("ped"):
        if p["j"] in js:
            a, b = (tuple(q) for q in p["pts"])
            n = M.left(M.unit(M.sub(b, a)))
            out["walks"].append(((p["j"], p["ph"]), [[M.add(a, n, z * p["w"] / 2 * S), M.add(b, n, z * p["w"] / 2 * S)] for z in (-1, 1)]))
    return out


def detectors(net, det):
    """[(outline, when it was on, whether it covers a length of road)] of the detectors in a run, in the drawing."""
    m, out = net.m, []
    for ref, kind, near, far, log in det:
        arm, l, i = m.lane(ref)
        ax, sd, (o0, o1) = M.clean(arm["pts"]), m.side(arm), m.band(arm, i)
        L, back = M.length(ax), l["back"] * m.S
        zone = kind in ("radar", "video", "track")
        part = M.cut(ax, min(back + near * m.S, L), min(back + far * m.S, L))
        if M.length(part) < 1e-6:
            continue
        edge = 0.35 if zone else 0.7
        out.append((M.offset(part, (o0 + edge) * sd) + M.offset(part, (o1 - edge) * sd)[::-1], [list(q) for q in log], zone))
    return out


def seen(log, t):
    """Whether a detector is on at t."""
    i = bisect.bisect_right(log, [t, 1e9]) - 1
    return i >= 0 and t < log[i][1]


def walking(g, which, t):
    """The colour of a crossing, given its (junction, phase)."""
    d = g["J"][which[0]]
    if not which[1] or not d["periods"]:
        return MARK
    on = any(b - a >= d["C"] or (t - a) % d["C"] < b - a for a, b in d["periods"].get(which[1], ()))
    return LAMP["G" if on else "R"]


def where(g, car, t):
    """How far along its route a vehicle is at t, or None when it is not there."""
    f = (t - car[2]) / g["dt"]
    j, kept = int(f), car[3]
    if f < 0 or j >= len(kept):
        return None
    return kept[j] + (kept[min(j + 1, len(kept) - 1)] - kept[j]) * (f - j)


def vehicle(track, x, kind, number):
    """[(points, colour)] to fill, in order. The first of each body is its outline."""
    S, out = track.S, []
    paint = PAINT[kind][number * 7 % len(PAINT[kind])]
    for what, p, u, long, wide in track.bodies(x, kind):
        l, h = M.left(u), wide / 2 * S
        def at(*so): return [(p[0] - u[0] * s * S + l[0] * o * h, p[1] - u[1] * s * S + l[1] * o * h) for s, o in so]
        if what in ("car", "van"):
            out.append((at((0, .6), (.5, 1), (long - .3, 1), (long, .75), (long, -.75), (long - .3, -1), (.5, -1), (0, -.6)), paint))
            a, b = (1.2, 1.75) if what == "car" else (0.7, 1.3)
            out.append((at((a, .85), (b, .7), (b, -.7), (a, -.85)), GLASS))
        elif what == "trailer":
            out.append((at((0, 1), (long, 1), (long, -1), (0, -1)), TRAILER))
        else:
            out.append((at((0, .85), (.3, 1), (long, 1), (long, -1), (.3, -1), (0, -.85)), paint))
            out.append((at((.25, .85), (.8, .85), (.8, -.85), (.25, -.85)), GLASS))
    return sorted(out, key=lambda q: q[1] == TRAILER)              # the trailer over the back of its cab


def people(g, S, t, least):
    """[[(points, colour), (points, colour)]] for everyone on foot at t. least: the narrowest to draw them, so that they
    can still be seen from far off; it is their true size when that is wider."""
    out = []
    for w, n, born, k, spots, far in g["people"]:
        if not born <= t < k + 60:
            continue
        i = max(bisect.bisect_right(spots, [t, 99]) - 1, 0)
        since, back, aside = spots[i]
        a, b = g["walks"][w]["pts"][::-1] if far else g["walks"][w]["pts"]
        L, v = M.dist(a, b) / S, sim.WALK
        if t >= k - back / v:
            x = v * (t - k)
        elif i == 0:
            x = min(v * (t - born) - sim.ASIDE, 0) - back
        else:                                                    # moving up to a place nearer the road
            b0, a0 = spots[i - 1][1:]
            z = min(v * (t - since) / max(math.hypot(b0 - back, a0 - aside), 1e-6), 1)
            x, aside = -(b0 + (back - b0) * z), a0 + (aside - a0) * z
        if x > L + sim.ASIDE:
            continue
        u = M.unit(M.sub(b, a))
        l = M.left(u)
        p = M.add(M.add(a, u, x * S), l, aside * S)
        h = max(0.26 * S, least / 2)
        def ring(r, s): return [(p[0] + (u[0] * r * math.cos(z) + l[0] * s * math.sin(z)) * h, p[1] + (u[1] * r * math.cos(z) + l[1] * s * math.sin(z)) * h)
                                for z in (i * math.pi / 4 + math.pi / 8 for i in range(8))]
        out.append([(ring(.7, 1.05), COATS[n * 5 % len(COATS)]), (ring(.38, .38), HAIR)])
    return out


def on_foot(g, w, t):
    """(waiting, gone over) at a crossing."""
    mine = [q for q in g["people"] if q[0] == w]
    return sum(q[2] + sim.ASIDE / sim.WALK <= t < q[3] - q[4][-1][1] / sim.WALK for q in mine), sum(0 <= q[3] <= t for q in mine)


def stage_words(g, t, only=None):
    """The stage that is running, in words: of one junction, or shortly for all of them."""
    if only is None and len(g["J"]) == 1:
        only = list(g["J"])[0]
    out = []
    for j, d in g["J"].items():
        if only not in (None, j):
            continue
        k, now, then = t % d["C"], None, None
        for a, long, n in d["stages"]:
            if (k - a) % d["C"] < long:
                now = n
        if now is None and d["stages"]:
            then = min(d["stages"], key=lambda s: (s[0] - k) % d["C"])[2]
        if only:
            if not d["periods"]:
                return "No signals"
            return ("Stage %d   " % now if now else "Changing to stage %d   " % then if then else "") + (
                "%d s cycle on average" % d["base"] if "live" in d else "%d s cycle" % d["base"])
        out.append("J%d %s" % (d["no"], "stage %d" % now if now else "to stage %d" % then if then else "no signals" if not d["periods"] else "%d s cycle" % d["base"]))
    return "   ".join(out[:6])


CONTROL = {"fixed": ("Fixed time", "#ffa94d"), "va": ("Vehicle actuated (VA)", "#3ecfcf"), "plan": ("Look-ahead", "#bb9cf5")}   # the hues of the Control window


def control_words(g, only=None):
    """(how the signals shown are controlled, in words; a colour for it): of one junction, or of all of them."""
    how = [(d["no"], d.get("live", "fixed")) for j, d in g["J"].items() if only in (None, j) and d["periods"]]
    if not how:
        return "", MARK
    if len({k for _, k in how}) == 1:
        return CONTROL[how[0][1]][0] + " control", CONTROL[how[0][1]][1]
    return "   ".join("J%d %s" % (n, CONTROL[k][0]) for n, k in how[:6]), "#ffffff"


def level_words(g, t):
    """How far the traffic has built up, while it is doing so."""
    low, rise = g["ramp"]
    if not rise or low >= 100:
        return ""
    return "Traffic at %d%%" % (100 if t >= rise * 60 else low + (100 - low) * max(t, 0) / (rise * 60))
