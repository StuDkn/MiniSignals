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
    base = net.solve()
    for c in cycles:
        g, top = net.tune(jid, c, best, base)
        yield c, g, list(top)


def best_at(m, jid, cycles, best="prc", stop=lambda: False):
    """As here(), in the order they are finished, using up to four processors. stop() is asked now and then."""
    cycles = list(cycles)
    n = max(1, min(4, (os.cpu_count() or 2) - 1, len(cycles)))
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


if __name__ == "__main__":
    d = json.loads(sys.stdin.read())
    m_ = M.Model(d["scale"])
    m_.items = d["items"]
    for r_ in here(m_, d["jid"], d["cycles"], d["best"]):
        print(json.dumps(r_), flush=True)
