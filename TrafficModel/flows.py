"""Flows between zones: the origin and destination table of each period, and putting it on the connectors.

Nothing here talks to CADCraft or to the window. A zone's item keeps its own row of each table as
"od": {"AM": {zone id: PCU an hour}}, before any growth. A route is a list of connector ids.
"""
import model as M
import signals as G

NEAR = 1.25, 5.0            # routes up to this many times, and seconds, slower than the quickest are used
FREE = 0.8                  # lanes with no stop line only steer the choice above this much of what they can carry
PARTS, SWEEPS = 40, 6       # how finely traffic is shared between lanes, and how often it is shared again


def table(m, name=None):
    """{(from, to): PCU} of a period."""
    name = name or G.period(m)
    return {(z["id"], o): v for z in m.kind("zone") for o, v in z.get("od", {}).get(name, {}).items() if v}


def put(m, a, b, v, name=None):
    row = m.get(a).setdefault("od", {}).setdefault(name or G.period(m), {})
    if v:
        row[b] = v
    else:
        row.pop(b, None)
    m.touch(a, False)


def feeds(m, ref):
    """The lane itself and any short lanes that take traffic from it."""
    arm, l, i = m.lane(ref)
    ls = arm["lanes"]
    return [ref] + ["%s.%d" % (arm["id"], ls[i + d]["id"]) for d in (-1, 1)
                    if 0 <= i + d < len(ls) and ls[i + d]["short"] and ls[i + d]["feed"] == -d]


def routes(m):
    """{(from, to): [route, ...]}: every sensible way through the lanes from zone to zone."""
    out, ends = {}, {z["out"]: z["id"] for z in m.kind("zone") if z["out"]}
    after = {}
    for c in m.kind("conn"):
        after.setdefault(c["a"], []).append(c)
    time = {c["id"]: m.cruise(c)[1] for c in m.kind("conn")}
    def walk(z, ref, path, arms):
        for lane in (feeds(m, ref) if path else [ref]):
            for c in after.get(lane, ()):
                arm = c["b"].split(".")[0]
                if arm in arms:
                    continue
                if arm in ends:
                    out.setdefault((z, ends[arm]), []).append(path + [c["id"]])
                elif len(path) < 24:
                    walk(z, c["b"], path + [c["id"]], arms | {arm})
    for z in m.kind("zone"):
        a = m.get(z["in"])
        for l in a["lanes"] if a else ():
            walk(z["id"], "%s.%d" % (a["id"], l["id"]), [], {a["id"]})
    for k, rs in out.items():
        t = [sum(time[c] for c in r) for r in rs]
        out[k] = [r for r, s in zip(rs, t) if s <= min(t) * NEAR[0] + NEAR[1]]
    return out


def whole(parts, total):
    """Parts rounded to whole numbers that still add up to total."""
    if abs(total - round(total)) > 1e-6:
        return parts
    out = [int(p + 1e-9) for p in parts]
    for i in sorted(range(len(parts)), key=lambda i: out[i] - parts[i])[:int(round(total)) - sum(out)]:
        out[i] += 1
    return out


def assign(m, od=None, ways=None):
    """({connector: PCU}, [pairs with flow but no route]). Where there is a choice of lanes the traffic is shared so
    that the stop lines it uses are as evenly full as they can be; a short lane counts for less, by its length. Exits and
    arms that only join flow freely, so an uneven exit is no reason to queue in one lane: they count once nearly full."""
    od, ways = table(m) if od is None else od, routes(m) if ways is None else ways
    room, free = {}, set()
    for a in m.kind("arm"):
        for l in a["lanes"]:
            if a["dir"] == "out" or a.get("join"):
                free.add("%s.%d" % (a["id"], l["id"]))
            s = float(l["s"]) if l["sat"] == "typed" else 1900.0
            room["%s.%d" % (a["id"], l["id"])] = s * (min(1.0, l["short"] / 60.0) if l["short"] else 1.0)
    conn = {c["id"]: c for c in m.kind("conn")}
    load, lost = {r: 0.0 for r in room}, [k for k in od if not ways.get(k)]
    pairs = [k for k in od if ways.get(k)]
    use = {k: [r and sorted({x for c in r for x in (conn[c]["a"], conn[c]["b"])}) for r in ways[k]] for k in pairs}
    share = {k: [0.0] * len(ways[k]) for k in pairs}
    def add(k, i, v):
        share[k][i] += v
        for x in use[k][i]:
            load[x] += v
    def best(k, v):
        def cost(i):
            t = 0.0                                              # cubed, so the fullest lanes matter most but every one counts
            for x in use[k][i]:
                f = (load[x] + v) / room[x]
                t += f ** 3 * (0.001 if x in free and f < FREE else 1.0)
            return t, i
        return min(range(len(use[k])), key=cost)
    for _ in range(PARTS):
        for k in pairs:
            add(k, best(k, od[k] / PARTS), od[k] / PARTS)
    for _ in range(SWEEPS):
        for k in pairs:
            if len(use[k]) > 1:
                for i, v in enumerate(list(share[k])):
                    add(k, i, -v)
                for _ in range(PARTS):
                    add(k, best(k, od[k] / PARTS), od[k] / PARTS)
    flows = {c: 0 for rs in ways.values() for r in rs for c in r}
    for k in pairs:
        for r, v in zip(ways[k], whole(share[k], od[k])):
            for c in r:
                flows[c] += v
    return flows, lost


def apply(m, name=None):
    """Put a period's table on the connectors. Connectors on no route between zones keep their flows."""
    name = name or G.period(m)
    flows, lost = assign(m, table(m, name))
    for c, v in flows.items():
        if G.flow_in(m, m.get(c), name) != v:
            G.set_flow(m, m.get(c), name, v)
    return lost


def from_turns(m):
    """Fill every period's table from the flows on the connectors. Only for one junction, where each turn is one pair."""
    ins, outs = {z["in"]: z["id"] for z in m.kind("zone") if z["in"]}, {z["out"]: z["id"] for z in m.kind("zone") if z["out"]}
    if len(m.kind("junc")) > 1:
        raise ValueError("With more than one junction, the turns do not say where traffic is going. Type the table instead.")
    if any(m.lane(c["b"])[0]["dir"] == "in" for c in m.kind("conn")):
        raise ValueError("Where one stop line leads to the next, the turns do not say where traffic is going. Type the table instead.")
    for c in m.kind("conn"):
        a, b = c["a"].split(".")[0], c["b"].split(".")[0]
        if a not in ins or b not in outs:
            raise ValueError("Arm %d has no zone. Press Add zones first." % m.get(b if a in ins else a)["no"])
    for name, _ in G.PERIODS:
        got = {}
        for c in m.kind("conn"):
            k = ins[c["a"].split(".")[0]], outs[c["b"].split(".")[0]]
            got[k] = got.get(k, 0) + G.flow_in(m, c, name)
        if any(got.values()) or table(m, name):
            for z in m.kind("zone"):
                z.setdefault("od", {})[name] = {b: v for (a, b), v in got.items() if a == z["id"] and v}
                m.touch(z["id"], False)


def add_zones(m):
    """A zone beyond the outer end of every arm that needs one. Returns how many."""
    n = 0
    for way, end in (("in", "in"), ("out", "out")):
        for a in m.kind("arm"):
            joined = m.conns(to=a["id"]) if way == "in" else m.conns(frm=a["id"])
            if a["dir"] == way and not joined and not any(z[end] == a["id"] for z in m.kind("zone")):
                axis = M.clean(a["pts"])
                m.add_zone(M.at(axis, M.length(axis) + 12 * m.S)[0])
                n += 1
    return n


def ends(m, name=None):
    """{zone: (PCU its lanes send, PCU its lanes take)} as the connectors have them."""
    name = name or G.period(m)
    def tot(cs): return sum(G.flow_in(m, c, name) for c in cs)
    return {z["id"]: (tot(m.conns(frm=z["in"])) if z["in"] else 0, tot(m.conns(to=z["out"])) if z["out"] else 0) for z in m.kind("zone")}
