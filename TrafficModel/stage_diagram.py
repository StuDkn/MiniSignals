"""A stage diagram from the model, made of the Staging tab's own blocks.

Works out which stages there are, and where each arrow, stop symbol and phase letter goes in a stage box.
Nothing here talks to CADCraft: the ribbon's Diagram from Model button shows the result and MiniSignals.lsp draws it.
Sizes are in metres for a box of BOX metres, as the blocks are drawn at 100%.
"""
import copy
import math
import re

import model as M
import signals as G

BOX, CORNER, EDGE = 30.0, 5.0, 0.6         # the box, the square its number stands in, and what is kept clear at its sides
LEFT, RIGHT, AHEAD = (-2.5, 0.0, 2.5, 8.1), (0.0, 0.0, 2.5, 8.1), (-1.1, 0.0, 1.1, 7.0)
# the blocks that show each choice of turns, and the room they take: x0, y0, x1, y1 from the foot of the arrow, facing north
ARROWS = {"A": (("GA0",), AHEAD), "ALR": (("GA1",), (-2.5, 0.0, 2.5, 7.0)), "AL": (("GA2",), (-2.5, 0.0, 1.1, 7.0)),
          "AR": (("GA3",), (-1.1, 0.0, 2.5, 7.0)), "R": (("GA4",), RIGHT), "L": (("GA5",), (-2.5, 0.0, 0.0, 8.1)),
          "LR": (("GA5", "GA4"), (-2.5, 0.0, 2.5, 8.1))}
STOP = (-1.25, 0.0, 1.25, 5.42)
WALK = (-1.1, -3.5, 1.1, 3.5)

_A = [((0, 0), (0, 7)), ((-1.1, 5.41), (0, 7), (1.1, 5.41))]
_R = [((0, 3.5), (2.5, 3.5)), ((0.91, 2.4), (2.5, 3.5), (0.91, 4.6))]
_T = [((0, 0), (0, 7), (2.5, 7)), ((0.91, 5.9), (2.5, 7), (0.91, 8.1))]


def _flip(ls): return [tuple((-x, y) for x, y in l) for l in ls]


# the lines of each block, for a picture of the diagram; what is drawn in CADCraft is the block itself
LINES = {"GA0": _A, "GA1": _A + _R + _flip(_R), "GA2": _A + _flip(_R), "GA3": _A + _R, "GA4": _T, "GA5": _flip(_T),
         "GA6": [((0, -3.5), (0, 3.5)), ((-1.1, 1.91), (0, 3.5), (1.1, 1.91)), ((-1.1, -1.91), (0, -3.5), (1.1, -1.91))],
         "STP1": [((0, -3.5), (0, 3.5)), ((-0.97, 3.5), (0.97, 3.5)), ((-0.97, -3.5), (0.97, -3.5))],
         "STP2": [((0, 0), (0, 5.42)), ((-1.25, 5.42), (1.25, 5.42))]}


def busy(m):
    """The periods that have traffic; all of them in a model with no flows yet. Opening a period copies the stages of the one before into it,
    so one without traffic can hold old stages that nothing uses."""
    return [k for k, _ in G.PERIODS if any(G.flow_in(m, c, k) for c in m.kind("conn") + m.kind("ped"))] or [k for k, _ in G.PERIODS]


def periods(m, jid):
    """[(period, a model that shows it)] that have traffic and stages for the junction, the one being shown first."""
    p, now, used, out = G.plan(m.get(jid)), G.period(m), busy(m), []
    for k, _ in [q for q in G.PERIODS if q[0] == now] + [q for q in G.PERIODS if q[0] != now]:
        if k not in used or k != now and k not in p.get("sets", {}):
            continue
        v = m if k == now else copy.deepcopy(m)
        if k != now:
            G.use(v, k)
        if any(s["stages"] for s in G.streams(G.plan(v.get(jid)))):
            out.append((k, v))
    return out


def whose(m, jid):
    """Which period any stages come from that are not in the first one's: [(period's name, [numbers])], so extra ones can be explained."""
    ps, out, known = periods(m, jid), [], set()
    nets = [G.Net(v) for _, v in ps]
    for n, (k, _) in enumerate(ps):
        now = {no for no, _, st in stages(nets, jid) if st and any(st == frozenset(x for x in y if x in nets[n].phases_in(jid, i))
               for i, s in enumerate(G.streams(nets[n].plan(jid))) for y in s["stages"])}
        if n and now - known:
            out.append((dict(G.PERIODS)[k], sorted(now - known)))
        known |= now
    return out


def stages(nets, jid):
    """The different stages of the periods in nets, in the order they are first met: [(number, stream, phases)].
    Each stream starts with its all red stage, with no phases: numbered as on the controller forms."""
    lists = {}
    for net in nets:
        for i, s in enumerate(G.streams(net.plan(jid))):
            have = net.phases_in(jid, i)
            for st in s["stages"]:
                st = frozenset(x for x in st if x in have)
                if st not in lists.setdefault(i, []):
                    lists[i].append(st)
    out, no = [], 0
    for i, l in sorted(lists.items()):
        for st in [frozenset()] + l:
            out.append((no, i, st))
            no += 1
    return out


# ---- where things go ----------------------------------------------------------
def turn(p, a): return p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a)


def corners(r, at, a):
    """The corners of a rectangle turned by a about the point at."""
    return [M.add(at, turn(p, a)) for p in ((r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]))]


def overlap(a, b, gap=0.25):
    """Whether two rectangles, given by their corners, come within gap of each other."""
    for s in (a, b):
        for i in (0, 1):
            u = M.unit(M.sub(s[i + 1], s[i]))
            p, q = [M.dot(u, v) for v in a], [M.dot(u, v) for v in b]
            if max(p) + gap <= min(q) or max(q) + gap <= min(p):
                return False
    return True


def marks(net, jid):
    """What the diagram shows: {"p" phase, "type", "arm", "at" stop line or middle of the crossing, "a" its angle from north,
    "side" metres to the driver's right, "lean" the way it turns, to put turns outside of ahead, "blocks", "room"}, once for each phase of each arm, and for each crossing."""
    m, out = net.m, []
    for p, d in net.phases(jid).items():
        for w in d["peds"]:
            pts = [tuple(q) for q in m.get(w)["pts"]]
            v = M.sub(pts[-1], pts[0])
            out.append({"p": p, "type": "ped", "arm": w, "at": M.at(pts, M.length(pts) / 2)[0], "a": math.atan2(-v[0], v[1]), "side": 0.0,
                        "blocks": ("GA6",), "room": WALK})
        arms = {}
        for r in d["lanes"]:
            arms.setdefault(m.lane(r)[0]["id"], []).append(r)
        for a, rs in arms.items():
            ways = {m.turn(net.conns[c]["c"]) for c in d["conns"] if net.conns[c]["c"]["a"] in rs}
            key = "".join(t for t in "ALR" if t in ways or t == "R" and "U" in ways) or "A"
            ends = [m.lane_end(r, True) for r in rs]
            u = ends[0][1]
            at = tuple(sum(e[0][i] for e in ends) / len(ends) for i in (0, 1))
            blocks, room = ARROWS[key]
            room = tuple(f(x, y) for f, x, y in zip((min, min, max, max), room, STOP)) if d["type"] != "arrow" else room
            lean = {"L": -0.5, "R": 0.5}.get(key, 0.0) * (3 if d["type"] == "arrow" else 1)
            out.append({"p": p, "type": d["type"], "arm": a, "at": at, "a": math.atan2(-u[0], u[1]),
                        "side": M.dot(M.sub(at, m.lane_end(rs[0], True)[0]), M.neg(M.left(u))) / m.S + lane_side(m, rs[0]), "lean": lean,
                        "blocks": blocks, "room": room})
    return out


def lane_side(m, ref):
    arm, _, i = m.lane(ref)
    return sum(m.band(arm, i)) / 2


def place(ms, S, k, f, h):
    """The marks at k box metres for each metre on the road, with symbols at f of full size and letters h high:
    [(mark, foot, rectangle)], before they are moved into the box."""
    out, groups = [], {}
    for x in ms:
        groups.setdefault(x["arm"], []).append(x)
    for g in groups.values():
        if g[0]["type"] == "ped":
            x = g[0]
            foot = tuple(v / S * k for v in x["at"])
            out.append((x, foot, corners([v * f for v in x["room"]], foot, x["a"])))
            continue
        g.sort(key=lambda x: x["side"] + x["lean"])
        spots = []                                             # side by side, no closer than the arrows allow
        for x in g:
            w = [v * f for v in x["room"]]
            s = x["side"] * k
            if spots:
                s = max(s, spots[-1][0] + max(spots[-1][1] - w[0] + 0.5, h + 0.4))        # and their letters
            spots.append((s, w[2]))
        slip = sum(x["side"] * k - s[0] for x, s in zip(g, spots)) / len(g)
        for x, (s, _) in zip(g, spots):
            u = turn((0, 1), x["a"])
            line = tuple(v / S * k for v in x["at"])           # the point of the arrow is at the stop line
            foot = M.add(M.add(line, u, -8.1 * f), M.neg(M.left(u)), s + slip - x["side"] * k)
            out.append((x, foot, corners([v * f for v in x["room"]], foot, x["a"])))
    return out


def letters(put, h):
    """A place for each mark's letter, clear of the rest and nearer to its own mark than to any other. [(point, rectangle)], how many clash"""
    done, bad = [], 0
    for x, foot, _ in put:
        w = h * 0.45 * len(x["p"])
        r = (-w - 0.1, -h / 2, w + 0.1, h / 2)
        f = math.hypot(*M.sub(corners((0, 0, 1, 1), foot, x["a"])[1], foot))
        if x["type"] == "ped":
            b = 1.4 + w
            tries = [(b, 0), (-b, 0), (b, 1.5), (-b, 1.5), (b, -1.5), (-b, -1.5), (0, -4 - h / 2), (0, 4 + h / 2), (b, 3), (-b, 3), (b, -3), (-b, -3)]
        else:
            tries = [(0, -h / 2 - 0.5), (-w - 0.6, 1), (w + 0.6, 1), (-w - 0.6, 0), (w + 0.6, 0), (0, -h / 2 - 1.2), (-w - 0.6, -0.8), (w + 0.6, -0.8)]
        best = None
        for n, t in enumerate(tries):
            q = M.add(foot, turn(t, x["a"]))
            c = corners(r, q, 0.0)
            n_bad = sum(overlap(c, o[2], 0.15) for o in put) + sum(overlap(c, o[1], 0.15) for o in done)
            n_bad += sum(M.dist(q, o[1]) <= M.dist(q, foot) for o in put if o[0] is not x)
            if best is None or n_bad < best[0]:
                best = (n_bad, q, c)
            if not n_bad:
                break
        bad += best[0]
        done.append((best[1], best[2]))
    return done, bad


def layout(net, jid, arrow=1.0, letter=1.0):
    """Where everything goes in a stage box, the same in every one. arrow, letter: the sizes set for them over the size set for the boxes.
    {"scale": of the arrows, "high": of the letters, "marks": [(mark, its foot, its letter's place)], "clash": how many are too close}"""
    ms, best = marks(net, jid), None
    if not ms:
        return {"scale": arrow, "high": 2.0 * letter, "marks": [], "clash": 0}
    x0, y0 = ms[0]["at"]
    ms = [dict(x, at=(x["at"][0] - x0, x["at"][1] - y0)) for x in ms]
    corner = [(0, BOX - CORNER), (CORNER, BOX - CORNER), (CORNER, BOX), (0, BOX)]
    for n in range(14):
        f, h = arrow * (1 - 0.05 * n), 2.0 * letter * (1 - 0.03 * n)
        def tried(k):
            put = place(ms, net.m.S, k, f, h)
            let, bad = letters(put, h)
            pts = [p for x in put for p in x[2]] + [p for x in let for p in x[1]]
            lo, hi = (min(p[0] for p in pts), min(p[1] for p in pts)), (max(p[0] for p in pts), max(p[1] for p in pts))
            return put, let, bad, lo, hi
        def fits(t): return all(t[4][i] - t[3][i] <= BOX - 2 * EDGE for i in (0, 1))
        a, b = 0.0, 3.0                                        # the largest scale of road that fits
        for _ in range(12):
            c = (a + b) / 2
            a, b = (c, b) if fits(tried(c)) else (a, c)
        for k in (a, a * 0.92, a * 0.84):
            put, let, bad, lo, hi = t = tried(k)
            if not fits(t) and k:
                continue
            bad += sum(overlap(put[i][2], put[j][2]) for i in range(len(put)) for j in range(i))
            room = [(EDGE - lo[i], BOX - EDGE - hi[i]) for i in (0, 1)]
            for i, j in ((0.5, 0.5), (1, 0.5), (0.5, 0), (1, 0), (0, 0.5), (0.5, 1), (0, 0), (1, 1)):
                d = tuple(room[q][0] + (room[q][1] - room[q][0]) * z for q, z in ((0, i), (1, j)))
                hit = sum(overlap([M.add(p, d) for p in r], corner, 0.3) for r in [x[2] for x in put] + [x[1] for x in let])
                if best is None or bad + hit < best["clash"]:
                    best = {"scale": f, "high": h, "clash": bad + hit, "marks": [(x[0], M.add(x[1], d), M.add(l[0], d)) for x, l in zip(put, let)]}
                if not best["clash"]:
                    return best
    return best


def boxes(m, jid, red=False, arrow=1.0, letter=1.0):
    """[{"no", "stream", "blocks": [(block, x, y, degrees)], "letters": [(letter, x, y)] of the phases at green}] for each stage, and the layout.
    red: with the all red stages. Both are empty when the junction has no stages."""
    ps = periods(m, jid)
    if not ps:
        return [], None
    nets = [G.Net(v) for _, v in ps]
    net, out = nets[0], []
    lay = layout(net, jid, arrow, letter)
    for no, i, st in stages(nets, jid):
        if not st and not red:
            continue
        own, box = net.phases_in(jid, i), {"no": no, "stream": i, "blocks": [], "letters": []}
        for x, foot, at in lay["marks"]:
            on = x["p"] in st
            if x["p"] not in own or x["type"] == "arrow" and not on:       # a filter arrow that is off shows nothing
                continue
            for b in x["blocks"] if on else ("STP1",) if x["type"] == "ped" else ("STP2",):
                box["blocks"].append((b, foot[0], foot[1], math.degrees(x["a"]) % 360))
            if on:                                             # only what is at green has its letter
                box["letters"].append((x["p"], at[0], at[1]))
        out.append(box)
    return out, lay


def grid(bs, per):
    """(column, row) of each box, with per boxes in a row; each stage stream starts a new row."""
    out, c, r, last = [], 0, 0, None
    for b in bs:
        if last is not None and (b["stream"] != last or c == per):
            c, r = 0, r + 1
        out.append((c, r))
        c, last = c + 1, b["stream"]
    return out


def title(m, jid):
    """What is written over the diagram: the junction's name."""
    j = m.get(jid)
    return " ".join((j.get("name") or "").split()) or "Junction %d" % j["no"]


def lisp(bs, lay, per, name=""):
    """The diagram, with name over it, as the list that MSStageModel in MiniSignals.lsp draws."""
    q = lambda s: '"%s"' % str(s).replace("\\", "\\\\").replace('"', '\\"')
    out = []
    for b, (c, r) in zip(bs, grid(bs, per)):
        out.append("(%d %d %d (%s) (%s))" % (b["no"], c, r, " ".join("(%s %.4f %.4f %.4f)" % (q(k), x, y, a) for k, x, y, a in b["blocks"]),
                                             " ".join("(%s %.4f %.4f)" % (q(p), x, y) for p, x, y in b["letters"])))
    return "(setq *MS-STAGES* '(%.4f %.4f (%s) %s))" % (lay["scale"], lay["high"], " ".join(out), q(re.sub(r"[\\\\{}]", "", name)))
