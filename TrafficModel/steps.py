"""The checklist: what a model needs, in the order to do it, and how much of it the drawing has so far."""
import copy

import signals as G

DONE, TODO, EXTRA = "done", "todo", "extra"        # finished; still needed; only if the site has it


def some(names, n=4):
    return ", ".join(names[:n]) + (" and %d more" % (len(names) - n) if len(names) > n else "")


def many(n, one, more=None):
    return "%d %s" % (n, one if n == 1 else more or one + "s")


def steps(m, reported=False):
    """[(key, name, state, words, the item to look at or None)]. Flows and stages are those of the period shown."""
    m = copy.deepcopy(m)                           # looking at a plan can fill in what it lacks
    out = []
    def add(key, name, state, words, item=None): out.append((key, name, state, words, item))
    arms, conns, peds = m.kind("arm"), m.kind("conn"), m.kind("ped")
    ways = {w: [a for a in arms if a["dir"] == w] for w in ("in", "out")}
    lanes = {w: ["%s.%d" % (a["id"], l["id"]) for a in ways[w] for l in a["lanes"]] for w in ways}

    ok = ways["in"] and ways["out"]
    add("arms", "Arms and lanes", DONE if ok else TODO,
        "%s in, %s out" % (many(len(lanes["in"]), "lane"), len(lanes["out"])) if ok else
        "Trace them over your layout, or draw a Two-Way" if not arms else "Only %s so far" % ("entries" if ways["in"] else "exits"))

    loose = [r for r in lanes["in"] if not m.conns(frm=r)] + [r for r in lanes["out"] if not m.conns(to=r)]
    add("connect", "Connect the lanes", DONE if ok and not loose else TODO,
        "Join each entry lane to the exits it feeds" if not conns else
        "Not joined: lane " + some([m.label(r) for r in loose]) if loose else many(len(conns), "connector"), loose[0] if loose else None)

    flowing = any(c["flow"] for c in conns)
    bare = [a for a in arms if not any(a["id"] in (z["in"], z["out"]) for z in m.kind("zone"))
            and not (m.conns(to=a["id"]) if a["dir"] == "in" else m.conns(frm=a["id"]))]
    add("zone", "Zones", DONE if arms and not bare else EXTRA if flowing else TODO,
        "One at the end of each arm: click to add them all" if len(bare) == len(arms) else
        "None on arm " + some(["%d" % a["no"] for a in bare]) if bare else many(len(m.kind("zone")), "zone"))

    name = dict(G.PERIODS)[G.period(m)]
    empty = [a for a in ways["in"] if m.conns(frm=a["id"]) and not any(c["flow"] for c in m.conns(frm=a["id"]))]
    add("flows", "Traffic flows, " + name, DONE if flowing and not empty else TODO,
        "Type them in the zone table, or on each connector" if not flowing else
        "None from arm " + some(["%d" % a["no"] for a in empty]) if empty else "%g PCU an hour" % sum(
            c["flow"] for c in conns if not m.conns(to=c["a"])))

    walked = [p for p in peds if p.get("flow")]
    add("ped", "Crossings", DONE if peds else EXTRA, "If there are any" if not peds else many(len(peds), "crossing") + (
        ", walkers given for %d" % len(walked) if walked else ""))

    lit = [r for r in lanes["in"] if m.lane(r)[1]["sig"]]
    dark = [r for r in lit if not m.lane(r)[1]["ph"]]
    mute = [p for p in peds if not p["ph"]]
    letters = {m.lane(r)[1]["ph"] for r in lit} | {p["ph"] for p in peds}
    lack = ["lane " + m.label(r) for r in dark] + ["crossing P%d" % p["no"] for p in mute]
    signalled = lit or peds or not ways["in"]
    add("phases", "Phase letters", EXTRA if not signalled else TODO if lack or not arms else DONE,
        "No lane here has signals" if not signalled else
        "Give each signalled lane and crossing its letter" if not letters - {""} else "None on " + some(lack, 3) if lack else
        "Phases " + ", ".join(sorted(letters - {""})), (dark + [p["id"] for p in mute] + [None])[0])

    def letter(c): return m.lane(c["a"])[1]["ar"] or m.lane(c["a"])[1]["ph"]
    turns = [(c, [o for o in m.opposers(c) if o["id"] not in c["gw"]]) for c in conns if m.turn(c) == "R" and m.lane(c["a"])[1]["sig"]]
    left = [c for c, ops in turns if ops]
    same = [c for c, ops in turns if any(letter(c) in ("", letter(o)) for o in ops)]
    together = [set(q) for j in m.kind("junc") for s in G.streams(G.plan(j)) for q in s["stages"]]
    meet = [c for c, ops in turns if any({letter(c), letter(o)} <= q for o in ops for q in together)]
    owing = [c for c in conns if m.owing(c)]
    entering = [c for c in owing if m.circling(c)] or owing
    split = m.undecided()
    if entering and not split:
        ring = bool(m.circling(entering[0]))
        add("giveway", "Give way", TODO, ("Onto the roundabout: %s. Press Roundabout" if ring else "Without signals: %s. Press Junction") % some([m.label(c["id"]) for c in entering], 2), entering[0]["id"])
    elif split:
        add("giveway", "Give way", TODO, "Say which is the side road: %s" % some(["%s or %s" % tuple(m.label(x["a"]) for x in q) for q in split], 2), split[0][0]["a"])
    elif left:
        show = same or meet or left
        names = some([m.label(x["id"]) for x in show], 2)
        add("giveway", "Give way", TODO if same and not lack else EXTRA,
            "%s across oncoming traffic: give letters first" % many(len(left), "right turn") if lack else
            ("Needed by right turn " if same else "Runs with oncoming traffic, no give way: " if meet else "Kept apart by its phases: ") + names, show[0]["id"])
    else:
        n = sum(bool(c["gw"]) for c in conns)
        add("giveway", "Give way", DONE if n else EXTRA, "%s in gaps" % many(n, "movement") if n else "For right turns in gaps, side roads and roundabouts, if there are any")

    net = G.Net(m)
    js = [j for j in m.kind("junc") if net.phases(j["id"])]
    bad = [(j, f) for j in js for f in net.faults(j["id"])]
    add("signals", "Stages, " + name, EXTRA if not signalled else DONE if js and not bad else TODO,
        "Not needed without signals" if not signalled else
        "Open Signals and press Suggest" if not js or not any(s["stages"] for j in js for s in G.streams(net.plan(j["id"]))) else
        (bad[0][1] if len(js) == 1 else "J%d: %s" % (bad[0][0]["no"], bad[0][1])) if bad else
        some(["%s in %d s" % (many(len(net.plan(j["id"])["stages"]), "stage"), net.timeline(j["id"])["cycle"]) for j in js], 2), bad[0][0]["id"] if bad else None)

    shown = any(j.get("sig", {}).get("show") for j in m.kind("junc"))
    add("results", "Results", EXTRA if not signalled else DONE if shown else TODO, "Drawn on the lanes" if shown else "Draw the queues on the lanes")
    add("report", "Report", DONE if reported else TODO, "Saved, and nothing changed since" if reported else "A PDF to print")
    return out


def following(rows):
    """The step to do next, or None when all are done."""
    return next((r for r in rows if r[2] == TODO), None)
