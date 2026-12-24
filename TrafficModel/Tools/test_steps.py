"""Checks the checklist: python3 Tools/test_steps.py"""
import copy, os, sys
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import flows as F, make_test, model as M, signals as G, steps as S


def look(m, rep=False):
    was = copy.deepcopy(m.items)
    rows = S.steps(m, rep)
    assert m.items == was, "looking changed the model"
    n = S.following(rows)
    return {r[0]: r for r in rows}, n and n[0]


m = M.Model(1.0)
r, n = look(m); assert n == "arms" and not any(x[2] == S.DONE for x in r.values())
j = m.add_junction((22, 24))
w = m.add_arm([(-14, 7), (-75, 7)], "in", [3.25, 3.25])
r, n = look(m); assert n == "arms" and "entries" in r["arms"][3]
m = make_test.sample()
for c in m.kind("conn"): c["flow"] = 0
for a in m.kind("arm"):
    for l in a["lanes"]: l["ph"] = ""
m.kind("ped")[0]["ph"] = ""
for x in m.kind("zone"): m.remove(x["id"])
for c in m.kind("conn"): c["gw"] = []
r, n = look(m); assert n == "connect" and "3/3" in r["connect"][3], r["connect"]
m.remove_lane("A3.2") if not m.conns(frm="A3.2") else m.remove_lane([x for x in ("A3.1", "A3.2", "A3.3") if not m.conns(frm=x)][0])
r, n = look(m); assert n == "zone", (n, r)
F.add_zones(m)
r, n = look(m); assert n == "flows"
for c in m.kind("conn"): c["flow"] = 100
r, n = look(m); assert n == "phases" and r["flows"][3] == "600 PCU an hour", r["flows"]
for a, p in zip([a for a in m.kind("arm") if a["dir"] == "in"], "AAB"):
    for l in a["lanes"]: l["ph"] = p
r, n = look(m); assert n == "phases" and "P1" in r["phases"][3] and r["phases"][4] == m.kind("ped")[0]["id"]
m.kind("ped")[0]["ph"] = "C"
r, n = look(m); assert n == "giveway", (n, r)                        # both ways share phase A, and one turns right
c = m.get(r["giveway"][4]); c["gw"] = [o["id"] for o in m.opposers(c)]
r, n = look(m); assert n == "signals" and r["giveway"][2] == S.DONE
net = G.Net(m); p = net.plan("J1"); p["stages"] = net.suggest("J1"); p["green"] = [1] * len(p["stages"]); p["green"] = net.least("J1")
r, n = look(m); assert n == "results", (n, r["signals"])
G.plan(m.get("J1"))["show"] = True
r, n = look(m); assert n == "report"
assert look(m, True)[1] is None
G.use(m, "PM"); r, n = look(m); assert n == "flows" and "PM" in r["flows"][1]
for x in m.kind("ped"): x.pop("flow"), x.pop("flows", None)      # a drawing from before crossings had flows
look(m)
print("checklist checks passed")
