"""Best timings at several cycle times, worked out by other processes so that the window stays free.

Python runs one thread at a time, so a long search in a thread would hold the window up. Each helper
is this file run again: it is sent the model as one line of JSON and answers with a line for each cycle time.
"""
import json
import os
import queue
import subprocess
import sys
import threading

import model as M
import signals as G

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def here(m, jid, cycles, best="prc"):
    """The work itself: (cycle, greens of each stream, [seconds short, what was looked for, delay]) for each cycle time."""
    net = G.Net(m)
    if jid is None:                              # every junction together, each time from the timings they have now
        was = net.keep()
        for c in cycles:
            net.put(was)
            top = net.coordinate(cycle=c, quick=best == "quick")
            yield net.common(c), net.keep(), list(top)
        return net.put(was)
    base = net.solve()
    for c in cycles:
        g, top = net.tune(jid, c, best, base)
        yield c, g, list(top)


def best_at(m, jid, cycles, best="prc", stop=lambda: False):
    """As here(), in the order they are finished, using up to four processors, or eight where there are plenty. stop() is asked now and then."""
    cycles = list(cycles)
    n = max(1, min(8, (os.cpu_count() or 2) // 2 if (os.cpu_count() or 2) > 8 else min(4, (os.cpu_count() or 2) - 1), len(cycles)))
    got, ps = queue.Queue(), []
    def listen(p):
        for ln in p.stdout:
            got.put(ln)
        got.put(None)
    try:
        for k in range(n):
            p = subprocess.Popen([sys.executable, os.path.abspath(__file__)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=NO_WINDOW)
            ps.append(p)
            p.stdin.write(json.dumps({"scale": m.S, "items": m.items, "jid": jid, "cycles": cycles[k::n], "best": best}))
            p.stdin.close()
            threading.Thread(target=listen, args=(p,), daemon=True).start()
    except OSError:                                             # no helpers to be had: the rest is done here below
        pass
    left, open_ = set(cycles), len(ps)
    try:
        while open_ and not stop():
            try:
                ln = got.get(timeout=0.1)
            except queue.Empty:
                continue
            if ln is None:
                open_ -= 1
                continue
            r = json.loads(ln)
            left.discard(r[0])
            yield tuple(r)
        for r in here(m, jid, [c for c in cycles if c in left], best) if left and not stop() else ():
            yield r
            if stop():
                return
    finally:
        for p in ps:
            if p.poll() is None:
                p.kill()
            p.wait()


def best_cycle(net, most=120):
    """Set every junction to the one cycle time, with its greens and offsets, that has the least total delay over them all."""
    low, m = net.common(), net.m
    def tried(cycles, best): return sorted((top[-1], c, kept) for c, kept, top in best_at(m, None, sorted(set(cycles)), best))
    rough = tried([net.common(c) for c in range(low, max(most, low) + 1, 4)], "quick")
    ends = [c for v, c, _ in rough if v <= 1.15 * rough[0][0]]
    lo, hi = min(ends), max(ends)                # the offsets can favour another cycle time than the greens do, so look right along
    full = tried([c for _, c, _ in rough[:3]] + [net.common(lo + (hi - lo) * k // 5) for k in range(6)], "delay")
    near = {net.common(full[0][1] + d) for d in (-4, -3, -2, -1, 1, 2, 3, 4)} - {c for _, c, _ in full}
    full = sorted(full + (tried(near, "delay") if near else []), key=lambda r: r[:2])
    best = full[0]
    net.put(best[2])
    net.level(cycle=best[1])
    for j in net.timed():
        m.touch(j, False)
    return best[1]


if __name__ == "__main__":
    d = json.loads(sys.stdin.read())
    m_ = M.Model(d["scale"])
    m_.items = d["items"]
    for r_ in here(m_, d["jid"], d["cycles"], d["best"]):
        print(json.dumps(r_), flush=True)
