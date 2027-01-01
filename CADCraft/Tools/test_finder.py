"""Checks the ribbon's find box: what comes first for the words people type, and that every button can be found by its name."""
import json, os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import Finder

panels = json.load(open(os.path.join(HERE, "ribbon.json")))
es = Finder.entries(panels, extra=[{"text": "Rotate Block", "cmd": "MRotBlk"}, {"text": "Repeat Last Command", "cmd": "MSRepeat"}])
bad = 0
for text, first in (("zebra", "Zebra"), ("controller forms", "Controller Forms"), ("sheduel", "Schedule"), ("swept", "Swept Path"), ("yellow box", "Yellow Box"),
                    ("boq", "Quantities"), ("manhole", "Chamber"), ("rotate", "Rotate Block"), ("repeat", "Repeat Last"), ("MSZebra", "Zebra"), ("1041 taper", "1041 Tapered"),
                    ("traffic lights", "Traffic Lights"), ("intergreen", "Intergreen"), ("autotrack", "Swept Path"), ("primary", "Primary"), ("detecter", "Detect")):
    got = [e["name"] for e in Finder.find(es, text)]
    ok = bool(got) and first.lower() in got[0].lower()
    bad += not ok
    print("%-18s %s %3d  %s" % (text, "ok " if ok else "BAD", len(got), "; ".join(got[:4])))
lost = [e["name"] for e in es if e not in Finder.find(es, e["name"])[:8]]
bad += len(lost)
print("%d buttons; not in the first eight for their own name: %s" % (len(es), lost or "none"))
bad += bool(Finder.find(es, "")) + bool(Finder.find(es, "qqqqzzzz"))
print("finder: " + ("right" if not bad else "%d WRONG" % bad))
sys.exit(bool(bad))
