"""The link to CADCraft: drawing the model, reading it back, and picking points.

Every object carries hidden data (xdata, application MSMODEL): the item it belongs to,
such as A3.2, and on an item's first object the item itself. So the drawing holds the
model: it is saved with the DWG and CADCraft's own undo works on it.
"""
import base64
import glob
import json
import math
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time

APP = "MSMODEL"
OWN = "MS_Model_"                     # the model's own layers start with this
STYLE = "Mini_Signals_Arial"          # the same text style as Mini Signals
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WINDOWS = os.name == "nt"
HERE = os.path.dirname(os.path.abspath(__file__))
LSP = os.path.join(HERE, "TrafficModel.lsp")


def _version(path):
    m = re.search(r"cadcraft-(\d+(?:\.\d+)*)", path)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def find_cli():
    """cadcraft-cli: from the newest CADCraft AppImage (unpacked once, shared with Mini Signals),
    an unpacked CADCraft, a Windows install, or PATH."""
    if WINDOWS:
        roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)")]
        if os.environ.get("LOCALAPPDATA"):
            roots.append(os.path.join(os.environ["LOCALAPPDATA"], "Programs"))
        home = os.path.expanduser("~")
        roots += [home] + [os.path.join(home, d) for d in ("Downloads", "Desktop", "Documents")]
        found = [f for r in roots if r for pat in ("*CADCraft*/cadcraft-cli.exe", "*CADCraft*/*/cadcraft-cli.exe",
                                                  "*/*CADCraft*/cadcraft-cli.exe") for f in glob.glob(os.path.join(r, pat))]
        return (sorted(found, key=_version, reverse=True) + [shutil.which("cadcraft-cli") or ""])[0]
    apps = sorted(glob.glob(os.path.expanduser("~/Applications/cadcraft-*.AppImage")), key=_version, reverse=True)
    if apps:
        cache = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                             "mini-signals", os.path.basename(apps[0])[:-len(".AppImage")])
        cli = os.path.join(cache, "squashfs-root", "usr", "bin", "cadcraft-cli")
        if not os.path.exists(cli):
            os.makedirs(cache, exist_ok=True)
            subprocess.run([apps[0], "--appimage-extract", "usr/bin/cadcraft-cli"], cwd=cache,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        if os.path.exists(cli):
            return cli
    found = glob.glob(os.path.expanduser("~/Applications/cadcraft-*/usr/bin/cadcraft-cli"))
    return (sorted(found, key=_version, reverse=True) + [shutil.which("cadcraft-cli") or ""])[0]


def port_open(connect):
    host, port = connect.rsplit(":", 1)
    try:
        with socket.create_connection((host, int(port)), timeout=0.5):
            return True
    except OSError:
        return False


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def num(v):
    return repr(round(float(v), 7))


class Cad:
    def __init__(self, cli, connect):
        self.cli, self.connect = cli, connect
        self.p, self.i = None, 0
        self.prompt = ""                       # what CADCraft is asking for during a pick
        self.osmode = 0                        # the user's object snaps, while they are off for a pick
        self.asked = 0.0                       # when CADCraft was last asked how a pick is going
        self.handles = {}                      # item id -> handles of its objects
        self.tags = {}                         # handle -> item or lane, such as A3.2
        self.out = os.path.join(tempfile.gettempdir(), "traffic-model-pick-%d.txt" % os.getpid())

    # -- the bridge
    def _rpc(self, method, params):
        self.i += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.i, "method": method, "params": params}) + "\n")
        self.p.stdin.flush()
        while True:
            ln = self.p.stdout.readline()
            if not ln:
                raise ConnectionError("The link to CADCraft closed")
            r = json.loads(ln)
            if r.get("id") == self.i:
                return r

    def tool(self, name, **args):
        if self.p is None or self.p.poll() is not None:
            if not self.cli:
                raise RuntimeError("CADCraft was not found on this computer")
            self.p = subprocess.Popen([self.cli, "mcp", "--connect", self.connect, "--lazy"], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                      creationflags=NO_WINDOW)
            self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "traffic-model", "version": "0.1"}})
            self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
            self.p.stdin.flush()
        r = self._rpc("tools/call", {"name": name, "arguments": args})
        if "error" in r:
            raise RuntimeError(r["error"].get("message", str(r["error"])))
        res = r["result"]
        txt = res["content"][0].get("text", "") if res.get("content") else ""
        if res.get("isError"):
            raise RuntimeError(txt)
        try:
            return json.loads(txt)
        except ValueError:
            return txt

    def run(self, command, **params):
        return self.tool("execute", command=command, params=params)

    def lisp(self, code):
        r = self.run("lisp", code=code)
        if isinstance(r, dict) and r.get("error"):
            raise RuntimeError(r["error"])
        v = r.get("value", "") if isinstance(r, dict) else r
        if v.startswith('"') and v.endswith('"'):
            v = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), v[1:-1])
        return v

    def close(self):
        if self.p:
            self.p.terminate()
            self.p = None

    # -- the drawing
    def state(self):
        s = self.tool("ui_inspect")["session"]
        doc = next((d for d in s["documents"] if d["active"]), None)
        return {"doc": (doc["index"], doc["path"], doc["title"]) if doc else None,
                "title": doc["title"] if doc else "", "rev": doc["revision"] if doc else 0,
                "busy": s["prompt"] != "Command:", "prompt": s["prompt"], "sel": s["selection"]}

    # Each message after the first in a run waits about 40 ms for CADCraft, so what can go together does.
    def ready(self, code):
        """Run code where the Lisp is loaded and the text style is there, loading them if this drawing or
        CADCraft is new, or the file has changed. Returns the string that code gives."""
        stamp = str(int(os.path.getmtime(LSP)))
        ask = '(if (and (= *MOD-STAMP* %s) (tblsearch "STYLE" %s)) (progn (setq *MOD-OUT* %s) (strcat "Y" %s)) "N")' % (
            q(stamp), q(STYLE), q(self.out.replace("\\", "/")), code)
        r = self.lisp(ask)
        if r[:1] != "Y":
            self.lisp("(load %s)" % q(LSP.replace("\\", "/")))
            self.lisp("(setq *MOD-STAMP* %s)" % q(stamp))
            if self.lisp('(if (tblsearch "STYLE" %s) "Y" "N")' % q(STYLE)) != "Y":
                self.run("style", name=STYLE, font="arial.ttf", current=False)
            r = self.lisp(ask)
        if r[:1] != "Y":
            raise RuntimeError("CADCraft did not load TrafficModel.lsp")
        return r[1:]

    def prepare(self): self.ready('""')

    UNITS = {4: 1000.0, 5: 100.0, 1: 39.37007874, 2: 3.280839895}
    DUMP = '(strcat (itoa (getvar "insunits")) "\n" (mod-dump))'

    def scale(self): return self.UNITS.get(int(float(self.lisp('(itoa (getvar "insunits"))'))), 1.0)

    def read(self):
        """[(item, its points on the drawing)] for the whole model."""
        return self.parse(self.ready(self.DUMP))[1]

    def read_all(self):
        """(scale, what read() gives), in one message."""
        return self.parse(self.ready(self.DUMP))

    def parse(self, text):
        self.handles, self.tags, found = {}, {}, []
        units, _, rows = text.partition("\n")
        for ln in rows.split("\n"):
            f = ln.split("|")
            if len(f) < 4:
                continue
            h, tag, pts, data = f
            iid = tag.split(".")[0]
            item = None
            if data:
                try:
                    item = json.loads(base64.b64decode(data))
                except ValueError:
                    continue
                found.append((item, [tuple(float(v) for v in p.split(",")) for p in pts.split(";") if p]))
            self.handles.setdefault(iid, []).append(h)
            self.tags[h] = tag
        return self.UNITS.get(int(units), 1.0), found

    # -- the layers that are not the model's
    def others(self):
        """The layers that are on and are not the model's own."""
        return [l["name"] for l in self.tool("inspect_drawing", entities=False, layers=True)["layers"] if l["on"] and not l["name"].startswith(OWN)]

    @staticmethod
    def layers(names, on):
        """Lisp to turn layers on or off. Each is asked for by itself, so one that has gone does not stop the rest."""
        if on:
            each = " ".join('"_On" ' + q(n.replace("#", "?")) for n in names)       # a # would mean any digit
            return '(command "_.-LAYER" %s "")' % each if names else ""
        return '(command "_.-LAYER" "_Off" "*" "_Y" "_On" "%s*" "")' % OWN if names else ""

    def draw(self, model, extra=(), also=""):
        """Draw the changed items again, as one step for CADCraft's undo. extra: the shapes of the results.
        also: Lisp to run in the same step.
        Returns the drawing read back in the same message, as read_all() does."""
        gone = [h for i in model.gone | model.dirty | {"RES"} for h in self.handles.get(i, ())]
        code = ["(mod-del (quote (%s)))" % " ".join(q(h) for h in gone)] if gone else []
        for iid in sorted(model.dirty):
            if iid not in model.items:
                continue
            sh = model.shapes(iid)
            data = base64.b64encode(json.dumps(model.items[iid], separators=(",", ":")).encode()).decode()
            code.append("(setq mod-e0 (mod-last))")
            order = [sh[0]] + [s for s in sh[1:] if s["t"] == "fill" and s["alpha"] < 1]
            for n, s in enumerate(order + [s for s in sh[1:] if s not in order]):
                code += self.entity(s, data if n == 0 else "")
            code.append("(mod-group %s mod-e0)" % q("MSM_" + iid))
        for e in extra:
            code += self.entity(e, "")
        if also:
            code = ['(command "_.UNDO" "_Begin")'] + code + [also, '(command "_.UNDO" "_End")']
        got = self.parse(self.ready("(progn %s %s)" % ("\n".join(code), self.DUMP)))
        model.dirty, model.gone = set(), set()
        return got

    def entity(self, s, data):
        x = "(list -3 (list %s %s))" % (q(APP), " ".join("(cons 1000 %s)" % q(v) for v in
                                        [s["tag"]] + [data[i:i + 240] for i in range(0, len(data), 240)]))
        def rgb(c):
            return "(cons 420 %d)" % (c[0] << 16 | c[1] << 8 | c[2]) if c else "(cons 62 7)"
        def ent(kind, *codes):
            return "(entmake (list (cons 0 %s) (cons 100 \"AcDbEntity\") (cons 8 %s) %s %s))" % (
                q(kind), q(s["layer"]), " ".join(codes), x)
        def pl(pts, closed, w, col):
            v = " ".join("(list 10 %s %s) (cons 42 %s)" % (num(p[0]), num(p[1]), num(b)) for p, b in pts)
            return ent("LWPOLYLINE", rgb(col), '(cons 100 "AcDbPolyline")', "(cons 90 %d)" % len(pts),
                       "(cons 70 %d)" % closed, "(cons 43 %s)" % num(w), v)
        if s["t"] == "line":
            return [pl([(p, 0) for p in s["pts"]], int(s["closed"]), s["w"], s["rgb"])]
        if s["t"] == "fill":
            p = s["pts"]
            p = [p[0], p[1], p[2], p[2]] if len(p) == 3 else [p[0], p[1], p[3], p[2]]
            a = ["(cons 440 %d)" % (0x02000000 | int(255 * s["alpha"]))] if s["alpha"] < 1 else []
            return [ent("SOLID", rgb(s["rgb"]), *a, '(cons 100 "AcDbTrace")',
                        *["(list %d %s %s 0.0)" % (10 + i, num(v[0]), num(v[1])) for i, v in enumerate(p)])]
        if s["t"] == "disc":                   # a wide ring with no hole
            (cx, cy), r = s["c"], s["r"]
            h = r / 2
            w, e = (cx - h, cy), (cx + h, cy)
            if s["rgb2"]:
                body = [pl([(w, 1), (e, 0)], 0, r, s["rgb2"]), pl([(e, 1), (w, 0)], 0, r, s["rgb"])]
            else:
                body = [pl([(w, 1), (e, 1)], 1, r, s["rgb"])]
            return body + [ent("CIRCLE", rgb((40, 42, 46)), '(cons 100 "AcDbCircle")',
                               "(list 10 %s %s 0.0)" % (num(cx), num(cy)), "(cons 40 %s)" % num(r))]
        x0, y0 = s["p"]
        return [ent("TEXT", rgb(s["rgb"]), '(cons 100 "AcDbText")', "(list 10 %s %s 0.0)" % (num(x0), num(y0)),
                    "(cons 40 %s)" % num(s["h"]), "(cons 1 %s)" % q(s["s"]), "(cons 50 %s)" % num(s["rot"]),
                    "(cons 7 %s)" % q(STYLE), "(cons 72 1)", "(list 11 %s %s 0.0)" % (num(x0), num(y0)),
                    '(cons 100 "AcDbText")', "(cons 73 2)")]

    # -- picking
    def start_pick(self, mode, prompts, snap, st=None):
        """Start a pick in CADCraft; finished() gives its points. mode: points (until Enter), two or one.
        snap False turns object snaps off, for clicking on lanes rather than on the drawing. st: the state, if just asked for."""
        if os.path.exists(self.out):
            os.remove(self.out)
        if (st or self.state())["busy"]:
            self.tool("cancel")
        self.snaps_back()
        was = self.ready('(progn (setq *MOD-MODE* %s *MOD-SAY* (list %s) mod-os (itoa (getvar "osmode"))) %s mod-os)' % (
            q(mode), " ".join(q(p) for p in prompts), "" if snap else '(setvar "osmode" 0)'))
        self.osmode = 0 if snap else int(was)
        self.tool("command_line", text="MODPICK")
        self.asked = time.monotonic()

    def stop_pick(self):
        self.tool("cancel")
        self.snaps_back()

    def snaps_back(self):
        if self.osmode:
            self.lisp('(setvar "osmode" %d)' % self.osmode)
        self.osmode = 0

    def finished(self):
        """None while the user is still picking, [] when cancelled, else the points."""
        if not os.path.exists(self.out):
            if time.monotonic() - self.asked < 0.15:            # looking for the file costs nothing; asking CADCraft does
                return None
            st = self.state()
            self.asked = time.monotonic()
            if st["busy"]:
                self.prompt = st["prompt"].strip().rstrip(":")
                return None
            time.sleep(0.05)
        rows = []
        if os.path.exists(self.out):
            time.sleep(0.03)
            with open(self.out) as f:
                rows = [tuple(float(v) for v in r.split(",")) for r in f if r.strip()]
            os.remove(self.out)
        self.snaps_back()
        return rows

    def undo(self, redo=False):
        """One step of the model back (or forward); steps that only picked points are passed over."""
        for _ in range(4):
            r = self.run("redo") if redo else self.run("undo", count=1)
            names = r.get("redone" if redo else "undone", []) if isinstance(r, dict) else []
            if not names or not all("MODPICK" in n.upper() for n in names):
                return bool(names)
        return True

    def zoom(self, x, y, h):
        self.run("zoom", mode="center", center=[x, y], height=h)
