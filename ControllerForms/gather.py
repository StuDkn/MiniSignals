"""Works out a junction's controller specification from the drawing and the traffic model.

Nothing here talks to CADCraft, to the forms or to a window. read() takes the lines that
ControllerForms.lsp writes; spec() turns them, and the model if there is one, into a plain dict:
  phases     {letter: {"type": T F I PD PU TN TF CD, "name", "min", "assoc", "len", ...}}
  conflicts  {frozenset((a, b))}      ig  {(losing, gaining): seconds}
  stages     [{"no", "stream", "phases", "red", "prims" or "window"}]    delays  [(phase, from, to, seconds)]
  maxima     [(period, {phase: seconds})]      plans  [{"name", "stream", "offset", "cycle", "moves": [(second, stage)]}]
  detectors, kinds (of detector), power, notes, check
Phase letters are the forms' own: after Z come AA, AB ... (Mini Signals writes A2, B2 ...).
"""
import copy
import math
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrafficModel"))
import model as M
import signals as G

LETTERS = [chr(65 + i) for i in range(26)] + ["A" + chr(65 + i) for i in range(6)]
PEDS = ("PD", "PU", "TN", "TF", "CD")
KINDS = {"PD": "Pedestrian, far side", "CD": "Pedestrian, far side with countdown", "PU": "Puffin, near side",
         "TN": "Toucan, near side", "TF": "Toucan, far side"}
ROADS = r"ROAD|RD|STREET|ST|LANE|HILL|PLACE|AVENUE|AVE|WAY|DRIVE|CLOSE|GROVE|PARADE|CRESCENT|GARDENS|BRIDGE|BYPASS|A\d+[A-Z]?|B\d{3,4}"
RUN, STOP, ROADCOL = "00B050", "FF0000", "E3E6EA"      # the forms' own green and red


def letter(s):
    s = str(s).strip().upper()
    return "A" + s[0] if re.fullmatch(r"[A-F]2", s) else s


def order(ls): return sorted(ls, key=lambda x: (LETTERS.index(x) if x in LETTERS else 99, x))


def num(s, d=0.0):
    try:
        return float(s)
    except ValueError:
        return d


def read(text):
    """The drawing's lines as a dict of lists."""
    d = {k: [] for k in ("block", "head", "letter", "ig", "loop", "stage", "stagetext", "text")}
    d["scale"] = 1.0
    for ln in text.split("\n"):
        k, *f = ln.split("|")
        if k == "scale":
            d["scale"] = num(f[0], 1.0)
        elif k in ("block", "letter", "stagetext", "text"):
            d[k].append({"s": f[0], "p": (num(f[1]), num(f[2])), "h": num(f[3]) if len(f) > 3 else 0.0})
        elif k == "head":
            d[k].append({"ph": letter(f[0]), "base": f[1], "state": f[2], "kind": f[3], "arrow": f[4], "p": (num(f[5]), num(f[6])),
                         "pole": f[7], "isarrow": f[8] == "1"})
        elif k == "ig":
            m = re.search(r"\d+", f[2])
            if m:
                d[k].append((letter(f[0]), letter(f[1]), int(m[0])))
        elif k == "loop":
            pts = [tuple(num(v) for v in p.split(",")) for p in f[3].split(";") if p]
            if pts:
                d[k].append({"s": f[0], "at": f[1], "kind": f[2], "p": tuple(sum(p[i] for p in pts) / len(pts) for i in (0, 1))})
        elif k == "stage":
            d[k].append({"s": f[0], "p": (num(f[1]), num(f[2])), "k": num(f[3], 1.0), "h": f[4]})
    return d


# ---- the drawing alone -------------------------------------------------------
def head_type(hs):
    """The forms' type of phase, from the heads drawn for it, and whether they disagree."""
    out = []
    for h in hs:
        st = h["state"].lower()
        if h["isarrow"]:
            t = "I" if "indicative" in h["arrow"] else "F" if "filter" in h["arrow"] else "T"
        elif h["kind"] in ("Pedestrian", "Toucan", "Equestrian"):
            near = st.startswith("near")
            t = ("TN" if near else "TF") if h["kind"] == "Toucan" else "PU" if near else "CD" if "countdown" in st else "PD"
        else:
            t = "T"
        if t not in out:
            out.append(t)
    return (out[0] if out else ""), len(out) > 1


def road_names(d):
    """[(name, place)] of the texts that look like the names of roads."""
    out = []
    for t in d["text"]:
        s = " ".join(re.sub(r"%%[uUoO]", "", t["s"]).split())
        if re.search(r"(?<![A-Z0-9])(%s)$" % ROADS, s.upper()) and re.fullmatch(r"[A-Za-z0-9'’.\-/() ]{3,40}", s) and not re.search(r"@|STANDARD|^CH\d|^LB\d", s.upper()):
            out.append((s.title().replace("'S", "'s").replace("’S", "’s") if s.isupper() and " " in s else s, t["p"]))
    return out


def loop_phase(name, phases):
    """The phase at the front of a loop's name, as Mini Signals writes them: AX1 is X1 of phase A."""
    s = name.upper().strip()
    if re.fullmatch(r"(IN|X|Y|Z|SL|SA|SD|STOP ?LINE)[ -]?\d*(-\d+)?", s):
        return ""
    for p in sorted(phases, key=len, reverse=True):
        for q in (p, p[1] + "2" if len(p) == 2 else p):
            if re.match(re.escape(q) + r"(IN|X|Y|Z|SL|SA|SD|STOP|[ -])", s):
                return p
    return ""


def drawn_stages(d, tags):
    """The stages in the boxes of the Staging tab: [{"no", "phases", "red", "window"}]."""
    out = []
    marks = [s for s in d["stage"] if s["s"] != "Stage_Block"]
    for b in [s for s in d["stage"] if s["s"] == "Stage_Block"]:
        (x, y), w = b["p"], 30 * b["k"]
        def inside(q): return x <= q[0] <= x + w and y <= q[1] <= y + w
        ms = [m for m in marks if inside(m["p"])]
        ph, words = [], ""
        for t in d["stagetext"]:
            if not inside(t["p"]):
                continue
            s = t["s"].strip().upper()
            if re.fullmatch(r"[A-Z]2?", s):
                m = min(ms, key=lambda m: M.dist(m["p"], t["p"]), default=None)
                if m and m["s"].upper().startswith("GA") and letter(s) not in ph:
                    ph.append(letter(s))
            else:
                words += " " + s
        n = re.search(r"\d+", tags.get(b["h"], ""))
        out.append({"no": int(n[0]) if n else None, "stream": 1, "phases": order(ph), "at": (y, x), "window": ((x, y), (x + w, y + w)),
                    "red": not ph and ("RED" in words or not any(m["s"].upper().startswith("GA") for m in ms))})
    if out and (any(s["no"] is None for s in out) or len({s["no"] for s in out}) < len(out)):
        out.sort(key=lambda s: (-s["at"][0], s["at"][1]))
        first = 0 if out[0]["red"] else 1
        for i, s in enumerate(out):
            s["no"] = i + first
    return sorted(out, key=lambda s: s["no"])


# ---- the model ---------------------------------------------------------------
def turns(m, cs):
    ws = []
    for t, w in (("L", "left"), ("A", "ahead"), ("R", "right"), ("U", "U-turn")):
        if any(m.turn(c) == t for c in cs):
            ws.append(w)
    return " and ".join([", ".join(ws[:-1]), ws[-1]] if len(ws) > 1 else ws)


def crossed(net, w):
    """The arms that a crossing goes over: those that end nearest to it."""
    m, line, near = net.m, [tuple(p) for p in w["pts"]], []
    for a in m.kind("arm"):
        if a["j"] == w["j"]:
            near.append((min(M.near(line, m.lane_end("%s.%d" % (a["id"], l["id"]), a["dir"] == "in")[0])[0] for l in a["lanes"]), a["no"], a))
    near.sort(key=lambda q: q[:2])
    return [a for d, _, a in near if d < near[0][0] + 4 * m.S]


def called(m, a): return a["name"].strip() or m.label(a["id"])


def model_phases(net, jid):
    m, out = net.m, {}
    ph = net.phases(jid)
    for p, x in ph.items():
        cs = [net.conns[c]["c"] for c in x["conns"]]
        if x["type"] == "ped":
            ws = [m.get(w) for w in x["peds"]]
            names = []
            for w in ws:
                over = [called(m, a) for a in crossed(net, w)]
                names.append(next((n for n in over if not re.fullmatch(r"(J\d+:)?Arm \d+", n)), over[0] if over else m.label(w["id"])))
            out[p] = {"type": "PD", "name": "Peds across " + ", ".join(dict.fromkeys(names)), "len": max(M.length(w["pts"]) for w in ws) / m.S}
        else:
            arms = {}
            for r in x["lanes"]:
                arms.setdefault(m.lane(r)[0]["id"], []).append(r)
            bits = []
            for a, rs in arms.items():
                arm = m.get(a)
                mine = [c for c in cs if c["a"].split(".")[0] == a]
                whole = {q["id"] for q in m.conns(frm=a)} == {c["id"] for c in mine}
                bits.append(called(m, arm) + ("" if not mine or whole and x["type"] != "arrow" else ", " + turns(m, mine)))
            t = "T" if x["type"] == "veh" else "I" if any(c["gw"] for c in cs) or any(m.turn(c) == "R" for c in cs) else "F"
            out[p] = {"type": t, "name": "; ".join(bits)}
            if t != "T":
                own = [m.lane(r)[1]["ph"] for r in x["lanes"] if m.lane(r)[1]["ph"]]
                if own:
                    out[p]["assoc"] = letter(own[0])
        out[p]["min"] = net.minimum(jid, p, ph)
        out[p]["src"] = "model"
    return {letter(k): v for k, v in out.items()}


def stage_prims(net, jid, stage):
    """A stage as shapes, in the forms' own style: green arrows run, red lines end at a dot, crossings are dashed."""
    m = net.m
    x0, y0, x1, y1 = G.view(net, jid)
    k = max(x1 - x0, y1 - y0) * 1.16
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    def P(p): return min(max(0.5 + (p[0] - cx) / k, 0.0), 1.0), min(max(0.5 - (p[1] - cy) / k, 0.0), 1.0)
    out = [{"t": "fill", "pts": [P(p) for p in e], "rgb": ROADCOL} for e in G.outlines(net, jid)]
    ph, marks = net.phases(jid), []
    for on in (False, True):
        for p, d in ph.items():
            if (p in stage) != on:
                continue
            if d["type"] == "ped":
                for q in d["peds"]:
                    pts = [P(tuple(v)) for v in m.get(q)["pts"]]
                    end = "triangle" if on else "oval"
                    out.append({"t": "line", "pts": pts, "rgb": RUN if on else STOP, "w": 2, "dash": True, "head": end, "tail": end})
                    marks.append((letter(p), pts[0], M.sub(pts[0], pts[-1]), on))
                continue
            seen = set()
            for c in d["conns"]:
                tr = [P(q) for q in G.track(net, c)]
                if on:
                    out.append({"t": "line", "pts": tr, "rgb": RUN, "w": 2, "tail": "triangle"})
                elif d["type"] != "arrow" and net.conns[c]["c"]["a"] not in seen and not any(net.conns[c]["c"]["a"] in ph[q]["lanes"] for q in stage if q in ph):
                    out.append({"t": "line", "pts": tr[:2], "rgb": STOP, "w": 2, "tail": "oval"})
                seen.add(net.conns[c]["c"]["a"])
            if d["conns"] and (on or d["type"] != "arrow"):
                ts = [[P(q) for q in G.track(net, c)[:2]] for c in d["conns"]]
                a = tuple(sum(t[0][i] for t in ts) / len(ts) for i in (0, 1))
                marks.append((letter(p), a, M.sub(ts[0][0], ts[0][1]), on))
    put = []
    for s, at, way, on in sorted(marks, key=lambda q: not q[3]):      # the letters beyond the start of each, clear of one another
        u = M.unit(way)
        for n in range(8):
            q = M.add(at, u, 0.065 + 0.03 * (n // 2))
            q = M.add(q, M.left(u), (0.055 * (n // 2 + n % 2)) * (1 if n % 2 else -1) if n else 0.0)
            q = min(max(q[0], 0.05), 0.95), min(max(q[1], 0.05), 0.95)
            if all(abs(q[0] - r[0]) > 0.085 or abs(q[1] - r[1]) > 0.085 for r in put):
                break
        put.append(q)
        out.append({"t": "text", "at": q, "s": s, "w": 15 if len(s) == 1 else 22, "rgb": RUN if on else STOP})
    return out


def periods(m, jid):
    """[(period, a model that shows it)] that have stages for the junction, the one being shown first."""
    p, now, out = G.plan(m.get(jid)), G.period(m), []
    for k, _ in [q for q in G.PERIODS if q[0] == now] + [q for q in G.PERIODS if q[0] != now]:
        if k != now and k not in p.get("sets", {}):
            continue
        v = m if k == now else copy.deepcopy(m)
        if k != now:
            G.use(v, k)
        if any(s["stages"] for s in G.streams(G.plan(v.get(jid)))):
            out.append((k, v))
    return out


def model_plans(m, jid, sp):
    """The stages, delays, greens and timing plans of every period into sp."""
    ps = periods(m, jid)
    if not ps:
        sp["check"].append(("Stages", "The traffic model has no stages for this junction yet: press Signals, then Suggest, in the Traffic Model."))
        return
    nets, names = {k: G.Net(v) for k, v in ps}, dict(G.PERIODS)
    lists = {}                                                # stream -> the different stages, in the order they are first met
    for k, _ in ps:
        for i, s in enumerate(G.streams(nets[k].plan(jid))):
            have = nets[k].phases_in(jid, i)
            for st in s["stages"]:
                st = frozenset(x for x in st if x in have)
                if st not in lists.setdefault(i, []):
                    lists[i].append(st)
    no, where = 0, {}
    first = nets[ps[0][0]]
    for i, l in sorted(lists.items()):
        sp["stages"].append({"no": no, "stream": i + 1, "phases": [], "red": True, "prims": stage_prims(first, jid, ())})
        for st in l:
            no += 1
            where[i, st] = no
            sp["stages"].append({"no": no, "stream": i + 1, "phases": order(letter(x) for x in st), "red": False, "prims": stage_prims(first, jid, st)})
        no += 1
    late = {}
    for k, _ in ps:
        net = nets[k]
        t = net.timeline(jid)
        if not t:
            continue
        sp["maxima"].append((names[k], {letter(p): sum(b - a for a, b in w[:1]) if len(w) == 1 else max([b - a for a, b in w] or [0])
                                        for p, w in t["periods"].items()}))
        for i, s in enumerate(G.streams(net.plan(jid))):
            r = t["streams"][i]
            have = net.phases_in(jid, i)
            if not r:
                continue
            nos = [where[i, frozenset(x for x in st if x in have)] for st in s["stages"]]
            n, moves = len(nos), []
            for q in range(n):
                a, b = nos[q], nos[(q + 1) % n]
                for p, v in G.late(s, q).items():
                    if v and p in have and a != b:
                        old = late.setdefault((letter(p), a, b), (v, names[k]))
                        if old[0] != v:
                            sp["check"].append(("Phase delays", "Phase %s, stage %d to %d: %d s in the %s but %d s in the %s. The form holds one: the first is used."
                                                % (letter(p), a, b, old[0], old[1], v, names[k])))
                off = (s.get("off", 0) if i else 0)
                for z in range(max(t["cycle"] // r["cycle"], 1) if s.get("twice") else 1):
                    moves.append(((r["inter"][q][0] + off + z * r["cycle"]) % t["cycle"], b))
            sp["plans"].append({"name": names[k], "stream": i + 1, "offset": net.plan(jid)["off"] % t["cycle"], "cycle": t["cycle"], "moves": sorted(moves)})
    sp["delays"] = [(p, a, b, v[0]) for (p, a, b), v in sorted(late.items(), key=lambda q: (q[0][1], q[0][2], q[0][0]))]
    if len(ps) > 1 and any(len(set(map(frozenset, (frozenset(st) for st in G.streams(nets[k].plan(jid))[0]["stages"])))) != len(lists[0]) for k, _ in ps):
        sp["notes"].append("Not every period uses every stage: the timing plans on Form XXI show which are used.")


# ---- both together -----------------------------------------------------------
def nearest_junction(m, p):
    """The junction whose stop lines, exits and crossings are nearest to a point."""
    best = None
    for j in m.kind("junc"):
        pts = [tuple(j["pos"])] if not best else []
        pts += [tuple(a["pts"][0]) for a in m.kind("arm") if a["j"] == j["id"]]
        pts += [tuple(q) for w in m.kind("ped") if w["j"] == j["id"] for q in w["pts"]]
        for q in pts:
            if best is None or M.dist(p, q) < best[0]:
                best = (M.dist(p, q), j["id"])
    return best and best[1]


def spec(d, m=None, jid=None, tags=None, title=None):
    """The specification. d: read(); m: the model, or None; jid: which of its junctions; tags: {handle: stage number}
    of the stage boxes; title: the title block's entries."""
    S, title, tags = d["scale"], title or {}, tags or {}
    sp = {"site": {}, "phases": {}, "conflicts": set(), "ig": {}, "stages": [], "delays": [], "maxima": [], "plans": [], "detectors": [],
          "kinds": [], "power": {}, "notes": [], "check": [], "mova": False, "alone": False, "model": bool(jid)}
    many = bool(jid) and len(m.kind("junc")) > 1
    def mine(p): return not many or nearest_junction(m, p) == jid
    heads, blocks = [h for h in d["head"] if mine(h["p"])], [b for b in d["block"] if mine(b["p"])]
    letters, loops = [x for x in d["letter"] if mine(x["p"])], []

    # -- the site
    j = m.get(jid) if jid else None
    named = j and j["name"].strip()
    sp["site"] = {"name": ", ".join(x for x in (title.get("PROJECT", "").strip(), named if named and (many or not title.get("PROJECT", "").strip()) else "") if x),
                  "customer": title.get("CLIENT", "").strip(),
                  "drawing": " ".join(x for x in (title.get("DWGNO", "").strip(), "Rev " + title["REV"].strip() if title.get("DWGNO", "").strip() and title.get("REV", "").strip(" -") else "") if x)}
    cabs = [b["s"][6:] for b in blocks if b["s"].startswith("Mcont-")]
    c = next((c for c in cabs if "Generic" not in c), "")
    r = re.match(r"(\w+) (Large|Small)", c)
    sp["site"]["make"] = "%s (%s cabinet)" % (r[1][0].upper() + r[1][1:], r[2].lower()) if r else ""

    # -- the phases
    net = G.Net(m) if jid else None
    by = {}
    for h in heads:
        if h["ph"]:
            by.setdefault(h["ph"], []).append(h)
    if net:
        sp["phases"] = model_phases(net, jid)
    known = set(sp["phases"])
    seen = set(by) | {letter(x["s"]) for x in letters if letter(x["s"]) in LETTERS}
    if net:
        for p in order((seen - known) & set(LETTERS)):
            sp["check"].append(("Phases", "Phase %s has signals on the drawing but is not in the traffic model. It is on Form VI only." % p))
        if seen:
            for p in order(known - seen):
                sp["check"].append(("Phases", "Phase %s is in the traffic model but has no phase letter by a signal on the drawing." % p))
    roads = road_names(d)
    for p in order(seen | {x for a, b, _ in d["ig"] for x in (a, b)} if not many else seen):
        t, mixed = head_type(by.get(p, []))
        if p not in sp["phases"]:
            sp["phases"][p] = {"type": t or "", "name": "", "src": "drawing"}
        x = sp["phases"][p]
        if mixed:
            sp["check"].append(("Phases", "Phase %s has different kinds of signal head on the drawing. Check its type on Form VI." % p))
        if x["src"] == "model" and t and not mixed and ((t in PEDS and x["type"] in PEDS) or (t in "FI" and x["type"] in "FI")):
            x["type"] = t                                       # the drawing knows which kind
        x["heads"] = len(by.get(p, []))
        if t == "" and x["type"] == "":
            sp["check"].append(("Phases", "Phase %s has no signal head on the drawing, so its type is not known." % p))
    for p in [p for p in sp["phases"] if p not in LETTERS]:
        sp["phases"].pop(p)
        sp["check"].append(("Phases", "Phase %s is left out: the forms go from A to AF." % p))
    sp["phases"] = {p: sp["phases"][p] for p in order(sp["phases"])}
    for p, x in sp["phases"].items():                          # an arrow drawn on the same head as its full phase
        if x["type"] in ("F", "I") and not x.get("assoc"):
            for h in by.get(p, []):
                q = next((g["ph"] for g in heads if g["p"] == h["p"] and not g["isarrow"] and g["ph"] and g["ph"] != p), None)
                if q:
                    x["assoc"] = q

    # -- conflicts and intergreens
    if net:
        sp["ig"] = {(letter(a), letter(b)): v for (a, b), v in net.intergreens(jid).items()}
        for a, b, v in d["ig"]:
            if not many and a in known and b in known and sp["ig"].get((a, b)) not in (None, v):
                sp["check"].append(("Intergreens", "%s to %s: %d s in the traffic model but %d s on the drawing. The model's is used." % (a, b, sp["ig"][a, b], v)))
    elif d["ig"]:
        sp["ig"] = {(a, b): v for a, b, v in d["ig"]}
    sp["conflicts"] = {frozenset(k) for k in sp["ig"]}
    for a, b in [k for k in sp["ig"] if (k[1], k[0]) not in sp["ig"]]:
        sp["check"].append(("Intergreens", "There is no intergreen from %s to %s, though there is one from %s to %s." % (b, a, a, b)))

    # -- stages, delays, greens
    if net:
        model_plans(m, jid, sp)
    if not sp["stages"]:
        sp["stages"] = drawn_stages(d, tags)
        for s in sp["stages"]:
            if not s["red"] and not s["phases"]:
                sp["check"].append(("Stages", "Stage %d is drawn with no phase letter by a green arrow." % s["no"]))
            for p in s["phases"]:
                if p not in sp["phases"]:
                    sp["check"].append(("Stages", "Stage %d has phase %s, which has no signals on the drawing." % (s["no"], p)))
    for s in sp["stages"]:
        for i, a in enumerate(s["phases"]):
            for b in s["phases"][i + 1:]:
                if frozenset((a, b)) in sp["conflicts"]:
                    sp["check"].append(("Stages", "Phases %s and %s run together in stage %d but have an intergreen between them." % (a, b, s["no"])))
    if len(sp["stages"]) > 32:
        sp["check"].append(("Stages", "There are more than 32 stages, with the all-red ones. The forms have room for 32."))
        sp["stages"] = sp["stages"][:32]
    staged = {p for s in sp["stages"] for p in s["phases"]}
    if staged:
        for p in sp["phases"]:
            if p not in staged:
                sp["check"].append(("Stages", "Phase %s does not run in any stage." % p))
    traffic = [p for p, x in sp["phases"].items() if x["type"] not in PEDS]
    sp["alone"] = bool(net) and any(x["type"] in PEDS for x in sp["phases"].values()) and bool(traffic) and not any(
        frozenset((a, b)) in sp["conflicts"] for a in traffic for b in traffic if a != b)

    # -- pedestrian times
    for p, x in sp["phases"].items():
        if x["type"] not in PEDS:
            continue
        after = max([v for (a, _), v in sp["ig"].items() if a == p] or [0]) - 2      # the last 2 s are the traffic's red and amber
        before = max([v for (_, b), v in sp["ig"].items() if b == p] or [0])
        if before:
            x["red"] = max(before - 3, 0)                      # after the amber
        if after > 1 and x.get("len"):
            if x["type"] in ("PU", "TN"):
                x["clear"] = min(max(after - int(math.ceil(x["len"] / M.WALK - 1e-6)), 1), 5)
                x["last"] = after - x["clear"]
            else:
                x["last"] = min(3, max(after - 3, 1))
                x["clear"] = after - x["last"]
        near = x["type"] in ("PU", "TN")
        for k, what, lo, hi in (("min", "invitation to cross", 4 if near else 6, 9 if near else 12), ("clear", "clearance", 1 if near else 3, 5 if near else 15)):
            if x.get(k) is not None and not lo <= x[k] <= hi:
                sp["check"].append(("Pedestrians", "Phase %s has %d s of %s; the form gives %d to %d s." % (p, x[k], what, lo, hi)))

    # -- detectors
    for l in d["loop"]:
        ref = m.hit(l["p"], ("lane",)) if jid else None
        lane = m.lane(ref) if ref else None
        if many and (lane[0]["j"] if lane else nearest_junction(m, l["p"])) != jid:
            continue
        p = loop_phase(l["s"], sp["phases"])
        if lane and lane[0]["dir"] == "in" and lane[1]["ph"]:
            q = letter(lane[1]["ph"])
            if p and p != q:
                sp["check"].append(("Detectors", "Loop %s is named for phase %s but lies in a lane of phase %s. The name is used." % (l["s"], p, q)))
            p = p or q
        loops.append(dict(l, ph=p, lane=lane))
    groups = {}
    for l in loops:
        groups.setdefault(l["s"] if l["s"] and l["s"] != "?" else id(l), []).append(l)
    blank = 0
    for g in groups.values():
        l, kind = g[0], "Inductive loop, " + re.sub(r" loop$", "", g[0]["kind"]).replace("Speed loop pair (SA/SD)", "speed pair")
        has = l["s"] if l["s"] and l["s"] != "?" else ""
        blank += 0 if has else len(g)
        tail = re.search(r"(\d+)$", l["s"])
        role = re.sub(r"^%s" % re.escape(l["ph"]) if l["ph"] else "^$", "", l["s"].upper())
        fast = l["kind"].startswith("Speed") or bool(re.match(r"(SA|SD)", role))
        sp["mova"] = sp["mova"] or l["kind"].startswith("MOVA")
        where = "%s m from stop line" % l["at"] if l["at"] else ""
        sp["detectors"].append({"name": has or "Loop with no label", "where": where, "kind": kind, "dem": l["ph"], "ext": l["ph"], "fast": fast,
                                "no": int(tail[1]) if tail else None, "n": len(g), "role": role, "p": l["p"]})
        if has and not l["ph"]:
            sp["check"].append(("Detectors", "The phase of loop %s is not known: start its name with the phase letter, as in AX1." % has))
    if blank:
        sp["check"].append(("Detectors", "%d loop%s no label." % (blank, " has" if blank == 1 else "s have")))
    sp["detectors"].sort(key=lambda x: (order_key(x["dem"]), {"IN": 0, "Z": 0, "Y": 1, "X": 2, "SL": 3}.get(re.sub(r"[^A-Z].*", "", x["role"]), 4), x["no"] or 0, x["name"]))
    if sp["mova"] and all(x["no"] for x in sp["detectors"]) and len({x["no"] for x in sp["detectors"]}) == len(sp["detectors"]):
        sp["detectors"].sort(key=lambda x: x["no"])
    else:
        for x in sp["detectors"]:
            x["no"] = None
    peds = [p for p, x in sp["phases"].items() if x["type"] in PEDS]
    def near_phase(p, want):
        """The phase of the nearest letter, of the phases wanted."""
        ls = [(M.dist(p, x["p"]), letter(x["s"])) for x in letters if letter(x["s"]) in want]
        ls += [(M.dist(p, h["p"]), h["ph"]) for h in heads if h["ph"] in want]
        if not ls and jid:
            ls = [(min(M.dist(p, tuple(q)) for q in w["pts"]), letter(w["ph"])) for w in m.kind("ped") if letter(w["ph"]) in want]
        return want[0] if len(want) == 1 else min(ls)[1] if ls else ""
    for start, kind, label, want in (("Mpbu-", "Push button unit", "Push buttons", peds), ("Mcam-Kerb", "Kerbside detector", "Kerbside detectors", peds),
                                     ("Mcam-MVD", "Above ground vehicle detector", "Above ground detector", traffic)):
        found = {}
        for b in blocks:
            if b["s"].startswith(start):
                found[near_phase(b["p"], want)] = found.get(near_phase(b["p"], want), 0) + 1
        for p, n in sorted(found.items(), key=lambda q: order_key(q[0])):
            sp["detectors"].append({"name": label + (", phase %s" % p if p else ""), "where": "%d no." % n, "kind": kind, "dem": p,
                                    "ext": p if want is traffic else "", "fast": False, "no": None, "n": n, "role": "", "p": None})
    for x in sp["detectors"]:
        k = next((k for k in sp["kinds"] if k["kind"] == x["kind"]), None)
        if not k:
            k = {"kind": x["kind"], "n": 0, "names": []}
            sp["kinds"].append(k)
        k["n"] += x["n"]
        k["names"].append(x["name"])
        x["type"] = sp["kinds"].index(k) + 1

    # -- names of phases that only the drawing has
    for p, x in sp["phases"].items():
        if x["name"]:
            continue
        if x["type"] in PEDS:
            x["name"] = "Pedestrians" if x["type"] in ("PD", "PU", "CD") else "Pedestrians and cyclists"
            continue
        at = [l["p"] for l in loops if l["ph"] == p] or [h["p"] for h in by.get(p, []) if h["base"] == "Primary"]
        best = min(((M.dist(q, r), n) for q in at for n, r in roads), default=None)
        if best and best[0] < 45 * S:
            x["name"], x["guess"] = best[1], True

    # -- how much equipment there is
    def count(f): return sum(1 for b in blocks if f(b["s"]))
    if blocks:
        sp["power"] = {"controllers": 1 if cabs else 0,
                       "above": count(lambda s: s.startswith("Mcam-")), "tactile": count(lambda s: s.startswith("Mpbu-") and "YES" in s),
                       "signs": count(lambda s: s.startswith("MiniSigsBoxSignNew")), "buttons": count(lambda s: s.startswith("Mpbu-")),
                       "near": sum(2 if "(2)" in b["s"] else 1 for b in blocks if b["s"].startswith("Mped-Near")),
                       "vehicle": count(lambda s: re.match(r"(Mpri|Msec|Mllcs)", s)), "far": count(lambda s: s.startswith("Mped-Far"))}
    sp["tactile"], sp["pbu"] = sp["power"].get("tactile", 0), sp["power"].get("buttons", 0)
    if m and any(j.get("hid") for j in m.kind("junc")):
        sp["check"].append(("Layout", "Model Only is on in the Traffic Model, so the pictures of the drawing will show only the model. Press it there, then press Read again."))
    # -- the part of the drawing to show: the signals, with the loops near them
    pts = [h["p"] for h in heads] + [l["p"] for l in loops]
    if jid:
        x0, y0, x1, y1 = G.view(net, jid)
        pts += [(x0, y0), (x1, y1)]
    if pts:
        pad = (14 if jid else 8) * S
        sp["area"] = (min(p[0] for p in pts) - pad, min(p[1] for p in pts) - pad, max(p[0] for p in pts) + pad, max(p[1] for p in pts) + pad)
    return sp


def order_key(p): return LETTERS.index(p) if p in LETTERS else 99
