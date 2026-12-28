"""Runs the same traffic through a junction under different signal control, several times over, and says what the difference
is and how sure of it one can be. No window in it; each run is a process of its own (see sim.run)."""
import copy
import math
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

import control
import model as M
import signals as G
import sim

RUNS, LEVELS, MINUTES = 8, (0.5, 0.75, 1.0, 1.25), 15
MEASURES = (("delay", "Delay", "s a vehicle", 1), ("stops", "Stops", "a vehicle", 2), ("queue", "Longest queue", "vehicles", 0),
            ("wait", "Walkers wait", "s", 0), ("through", "Vehicles through", "", 0))
MORE = ("through",)                                              # better when there is more of it
TIMES = (0.7, 1.0, 1.4, 2.0, 3.0)                                # longest greens to try, as a share of the plan's own


def spread_out(jobs, do, say, stop):
    """{job: do(job)} worked out side by side, leaving a processor free for CADCraft. None if stopped."""
    out, pool = {}, ThreadPoolExecutor(max(1, min(8, (os.cpu_count() or 2) - 1)))
    try:
        todo = {pool.submit(lambda j=j: None if stop() else do(j)): j for j in jobs}
        for f in as_completed(todo):
            if stop():
                return None
            out[todo[f]] = f.result()
            say(len(out), len(jobs))
        return out
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def compare(m, jid, modes=("fixed", "va", "plan"), levels=LEVELS, runs=RUNS, minutes=MINUTES, say=lambda n, of: None, stop=lambda: False):
    """{(mode, level): [the totals of each run]}. Run n of every mode has the same vehicles and people arriving at the same times."""
    jobs = [(c, l, n) for l in levels for n in range(1, runs + 1) for c in modes]
    got = spread_out(jobs, lambda j: sim.run(m, jid, minutes, j[2], j[0], j[1], True), say, stop)
    return got and {(c, l): [got[c, l, n] for n in range(1, runs + 1)] for c in modes for l in levels}


def mean(q): return sum(q) / len(q)


def difference(a, b, k):
    """(change from a to b in a measure, how far out it could be): the second is about twice its standard error."""
    d = [y[k] - x[k] for x, y in zip(a, b)]
    m = mean(d)
    return m, 2 * math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d)) if len(d) > 1 else float("inf")


def verdict(a, b, k):
    """"better", "worse", or "" when the runs differ too much among themselves to say."""
    d, e = difference(a, b, k)
    if abs(d) <= e or abs(d) < 1e-9:
        return ""
    return "better" if (d > 0) == (k in MORE) else "worse"


def longest(m, jid, runs=6, minutes=MINUTES, say=lambda n, of: None, stop=lambda: False):
    """The longest greens that give the least delay at the full flows: {stream: [seconds]}, or None if stopped. Its traffic is not
    that of compare(), so that they are not picked to suit it."""
    net, tries = G.Net(m), {}
    for k in TIMES:
        tries[k] = {str(i): [max(int(round(g * k)), l) for g, l in zip(s["green"], net.least(jid, i))] for i, s in enumerate(G.streams(net.plan(jid)))}
    def one(j):
        c = M.Model(m.S)
        c.items = copy.deepcopy(m.items)
        c.get(jid).setdefault("anim", {})["max"] = tries[j[0]]
        return sim.run(c, jid, minutes, 100 + j[1], "va", 1.0, True)["delay"]
    got = spread_out([(k, n) for n in range(runs) for k in TIMES], one, say, stop)
    return got and tries[min(TIMES, key=lambda k: (round(mean([got[k, n] for n in range(runs)]), 1), k))]


def able(m, jid):
    """Why this junction cannot be compared, or "" if it can."""
    if not m.get(jid):
        return "Draw a junction first."
    p = G.Net(m).plan(jid)
    if not any(s["stages"] for s in G.streams(p)):
        return "There are no stages yet. Open Signals and press Suggest."
    if not any(c["flow"] for c in m.kind("conn")):
        return "There is no traffic yet. Press Flows and type some in."
    return ""
