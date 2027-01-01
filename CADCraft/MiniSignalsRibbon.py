#!/usr/bin/env python3
"""Mini Signals ribbon for CADCraft.

A small window holding the Mini Signals ribbon (built from the original
AutoCAD CUIX layout). It talks to a running CADCraft through
`cadcraft-cli mcp --connect HOST:PORT`, loads MiniSignals.lsp into the
current drawing when needed and runs the commands on CADCraft's command line.

Start CADCraft with its control port open, e.g.
    cadcraft --control 7979
then run
    python3 MiniSignalsRibbon.py [--connect 127.0.0.1:7979] [--cli /path/to/cadcraft-cli]
"""

import argparse
import itertools
import csv
import glob
import json
import math
import os
import random
import time
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import tkinter.font as tkfont

try:
    from PIL import Image, ImageTk
except ImportError:  # icons fall back to text buttons
    Image = ImageTk = None

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import Quantities as QT                          # quantities, rates and costs
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Shared"))
import keys                                     # Enter on the number pad
import filebox                                  # the window for opening and saving files
import Finder
sys.path.append(os.path.join(os.path.dirname(HERE), "TrafficModel"))
import buildings as B_                           # the National Grid and the open map, shared with the Traffic Model
import cad
import BaseMap as BM                            # a base for a new drawing
import SignBuilder as SB                        # the directional sign layouts (Sign Builder)
ROOT = os.path.dirname(HERE) + os.sep           # the Mini_Signals folder
LSP = os.path.join(HERE, "MiniSignals.lsp")
XML = os.path.join(HERE, "MiniSignals.xml")
DEFAULTS_XML = os.path.join(HERE, "MiniSignals defaults.xml")   # what Reset puts back
ICONS = os.path.join(ROOT, "Icons")
STANDARDS = os.path.join(ROOT, "StandardDetails")
PREVIEWS = os.path.join(HERE, "Previews")
MANUAL = os.path.join(ROOT, "User Manual", "Mini Signals User Manual.pdf")
STYLE = "Mini_Signals_Arial"
BOLD_STYLE = "Mini_Signals_Arial_Bold"   # headings in the equipment schedule
RIBBON_SETTINGS = os.path.join(HERE, "ribbon_settings.json")
VERSION = "1.0 (CADCraft)"

WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""
# keep cadcraft-cli from opening a console window on Windows
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _windows_dirs():
    """Folders where a Windows install of CADCraft may live."""
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    la = os.environ.get("LOCALAPPDATA")
    if la:
        roots.append(os.path.join(la, "Programs"))
    # a CADCraft zip unpacked where it was downloaded, or onto the desktop
    home = os.path.expanduser("~")
    roots += [home] + [os.path.join(home, d) for d in ("Downloads", "Desktop", "Documents")]
    out = []
    for r in filter(None, roots):
        out += glob.glob(os.path.join(r, "*CADCraft*")) + glob.glob(os.path.join(r, "*", "*CADCraft*"))
    return out


def _find_windows(name):
    found = []
    for d in _windows_dirs():
        found += glob.glob(os.path.join(d, name)) + glob.glob(os.path.join(d, "*", name))
    out = []
    for f in found:   # the same folder can be reached from two search roots
        if os.path.normcase(os.path.abspath(f)) not in [os.path.normcase(os.path.abspath(g)) for g in out]:
            out.append(f)
    return out


def _cli_candidates():
    """Newest unpacked CADCraft first; an older cadcraft-cli on PATH may not
    speak to a newer app, so PATH comes last."""
    def ver(path):
        m = re.search(r"cadcraft-(\d+(?:\.\d+)*)", path)
        return tuple(int(x) for x in m.group(1).split(".")) if m else ()
    if WINDOWS:
        found = _find_windows("cadcraft-cli.exe")
    else:
        found = glob.glob(os.path.expanduser("~/Applications/cadcraft-*/usr/bin/cadcraft-cli"))
    return sorted(found, key=ver, reverse=True) + [shutil.which("cadcraft-cli") or ""]


DEFAULT_CLI = _cli_candidates()
TESTED_CADCRAFT = "0.22.1"     # the CADCraft this version of Mini Signals was tested with


def _version(path):
    m = re.search(r"cadcraft-(\d+(?:\.\d+)*)", path)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def default_cadcraft():
    """Newest CADCraft AppImage in ~/Applications (Linux) or the installed
    cadcraft.exe (Windows), else cadcraft on PATH."""
    if WINDOWS:
        found = [f for f in _find_windows("*.exe") if re.match(r"(?i)cadcraft(-\d.*)?\.exe$", os.path.basename(f))]
        if found:
            return sorted(found, key=_version, reverse=True)[0]
        return shutil.which("cadcraft") or ""
    found = glob.glob(os.path.expanduser("~/Applications/cadcraft-*.AppImage"))
    if found:
        return sorted(found, key=_version, reverse=True)[0]
    return shutil.which("cadcraft") or ""


def bundled_cadcraft():
    """A CADCraft kept inside the Mini_Signals folder (e.g. Mini_Signals/CADCraft-App/)."""
    pats = ["*/cadcraft*.exe", "*/*/cadcraft*.exe"] if WINDOWS else ["*/cadcraft*.AppImage", "*/*/cadcraft*.AppImage"]
    found = [f for pat in pats for f in glob.glob(os.path.join(ROOT, pat))
             if not os.path.basename(f).lower().startswith("cadcraft-cli")]
    return sorted(found, key=_version, reverse=True)[0] if found else ""


def to_setting(path):
    """Store a path relative to the Mini_Signals folder when it is inside it."""
    rel = os.path.relpath(path, ROOT) if os.path.splitdrive(path)[0] == os.path.splitdrive(ROOT)[0] else path
    return rel.replace("\\", "/") if not rel.startswith("..") else path


def from_setting(path):
    return os.path.normpath(os.path.join(ROOT, path)) if path and not os.path.isabs(path) else path


def cli_for_app(app):
    """The cadcraft-cli that belongs with a CADCraft program, if one can be found."""
    if not app:
        return None
    base = re.sub(r"(-linux)?(-x86_64|-aarch64)?\.AppImage$", "", app)
    for c in (os.path.join(base, "usr", "bin", "cadcraft-cli"),
              os.path.join(os.path.dirname(app), "cadcraft-cli" + EXE),
              os.path.join(os.path.dirname(app), "bin", "cadcraft-cli" + EXE)):
        if os.path.exists(c):
            return c
    if app.endswith(".AppImage") and os.path.isfile(app):
        return cli_from_appimage(app)
    return None


def cli_from_appimage(app):
    """An AppImage keeps cadcraft-cli inside it: unpack just that file, once per
    CADCraft version, into ~/.cache/mini-signals/<AppImage name>/."""
    cache = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                         "mini-signals", os.path.basename(app)[:-len(".AppImage")])
    cli = os.path.join(cache, "squashfs-root", "usr", "bin", "cadcraft-cli")
    if os.path.exists(cli):
        return cli
    try:
        os.makedirs(cache, exist_ok=True)
        subprocess.run([app, "--appimage-extract", "usr/bin/cadcraft-cli"], cwd=cache,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    return cli if os.path.exists(cli) else None


def load_ribbon_settings():
    try:
        with open(RIBBON_SETTINGS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_ribbon_settings(d):
    with open(RIBBON_SETTINGS, "w") as f:
        json.dump(d, f, indent=2)


def port_open(connect, timeout=0.5):
    host, port = connect.rsplit(":", 1)
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False

# buttons shown under the \u2630 menu whatever tab is open
GENERAL_BUTTONS = [
    {"text": "Rotate Block", "cmd": "^C^C_MRotBlk", "icon": "MROTBLK.png",
     "help": "Rotate any placed block about its insertion point with the mouse, "
             "as when it is inserted (north follows the cursor)"},
    {"text": "Repeat Last Command", "cmd": "MSRepeat", "icon": "MSREPEAT.png",
     "help": "Run the last Mini Signals command again, with the same type and choices"},
]

# in the \u2630 menu, and found by the find box
MENU_BUTTONS = [
    {"text": "Settings", "cmd": "MiniSigSettings", "icon": "MINISIGSETTINGS.png", "help": "Layers, colours, sizes and other defaults"},
    {"text": "User Manual", "cmd": "MSManual", "icon": "MSINFORMATION.png", "help": "Open the handbook (PDF help)"},
]
FAVOURITES = "Favourites"

# ribbon command -> dynamic block whose type is picked from thumbnails
STATE_BLOCKS = {
    "SGSTEEPDOWN": "Steep Hill Downwards",
    "SGSTEEPUP": "Steep Hill Upwards",
    "SGHEADROOM": "Maximum Headroom",
    "SGWATERCOURSE": "Water Course Alongside Road",
    "SGCYCLE": "Cycle Crossing",
    "SGNOTURN": "No Right Turn",
    "SGNOVEHICLES": "No Vehicles",
    "SGNOMOTORVEHICLES": "Motor Vehicles Prohibited",
    "SGGOODSWEIGHT": "Goods Vehicle Weight Limit",
    "SGSTRUCTURALWEIGHT": "Structural Weight Limit",
    "SGTUNNELGOODS": "Tunnel Dangerous Goods",
    "SGNOCARAVANS": "Towed Caravans Prohibited",
    "SGNOMOTORCYCLES": "Solo Motorcycles Prohibited",
    "SGNOHORSEDRAWN": "Horse Drawn Vehicles Prohibited",
    "SGLENGTHLIMIT": "Length Limit",
    "SGWIDTHLIMIT": "Width Limit",
    "SGHEIGHTLIMIT": "Height Limit",
    "SGBUSCYCLETAXI": "Buses Cycles and Taxis Only",
    "SGBUSCYCLEMOTO": "Buses Cycles and Motorcycles Only",
    "SGBUSCYCLEMOTOTAXI": "Buses Cycles Motorcycles and Taxis Only",
    "SGTRAMBUS": "Trams and Buses Only",
    "SGTRAMBUSCYCLE": "Trams Buses and Cycles Only",
    "SGTRAMBUSCYCLETAXI": "Trams Buses Cycles and Taxis Only",
    "SGTRAMBUSCYCLEMOTOTAXI": "Trams Buses Cycles Motorcycles and Taxis Only",
    "SGDISTANCEPLATE": "Distance Plate",
    "SGEXCEPTPLATE": "Exception Plate",
    "SGPARTTIME": "Part Time Signals Plate",
    "SGSPEEDLIMIT": "Speed Limit",
    "SGNATIONAL": "National Speed Limit",
    "SGMINIMUM": "Minimum Speed Limit",
    "SGMINIMUMEND": "End of Minimum Speed Limit",
    "SGZONE20END": "20 mph Zone Ends",
    "TSTOADS": "Migratory Toad Crossing",
    "TSFLOOD": "Flood",
    "TSNOSMOKING": "No Smoking",
    "TSICESNOW": "Ice or Snow",
    "TSUNEVENROAD": "Uneven Road",
    "TSSLIPPERYROAD": "Slippery Road",
    "TSOTHERDANGER": "Other Danger",
    "TSCYCLERACE": "Cycle Race or Test",
    "TSROADWORKS": "Road Works Temporary",
    "TSCHIPPINGS": "Loose Chippings",
    "ASPRIORITY": "Priority Over Oncoming",
    "ASONEWAY": "One Way Pedestrians",
    "ASRAMP": "Ramped Access",
    "ASSTEPS": "Stepped Access",
    "ASNOTHROUGH": "No Through Road",
    "ASNOTHROUGHJUNCTION": "No Through Road Junction Ahead",
    "ASSINGLETRACK": "Single Track Road",
    "ASTUNNELNAME": "Tunnel Name",
    "ASDUALAHEAD": "Dual Carriageway Ahead",
    "ASDUALFOR": "Dual Carriageway For",
    "ASNOHARDSHOULDER": "No Hard Shoulder",
    "ASLANEGAIN": "Lane Gain",
    "ASLANEDROP": "Lane Drop",
    "ASOVERTAKEAHEAD": "Overtaking Lane Ahead",
    "ASOVERTAKEFOR": "Overtaking Lane For",
    "ASOVERTAKEENDS": "Overtaking Lane Ends",
    "ASOVERTAKEENDSDUAL": "Overtaking Lane Ends Dual",
    "ASCOUNTDOWN": "Countdown Markers",
    "ASLANEDESTINATION": "Lane Destination",
    "ASUNSUITABLE": "Unsuitable For",
    "ASUNSUITABLEHGV": "Unsuitable For HGVs",
    "ASPOLICEWAITING": "Police Waiting",
    "ASBUSLANEJUNCTION": "Bus Lane At Junction",
    "ASCYCLELANEJUNCTION": "Cycle Lane At Junction",
    "ASCONTRAFLOW": "Contraflow Bus And Cycle Lane",
    "ASCYCLEROUTENUMBER": "Cycle Route Number",
    "ASLOOKBUS": "Look Bus Lane",
    "ASLOOKCYCLE": "Look Cycle Lane",
    "ASLOOKBUSCYCLE": "Look Bus And Cycle Lane",
    "ASLOOKTRAM": "Look Tramway",
    "ASCYCLISTSDISMOUNT": "Cyclists Dismount",
    "ASCYCLEPARKING": "Cycle Parking",
    "ASTAXIRANK": "Taxi Rank Information",
    "ASKEEPDISTANCE": "Keep Your Distance",
    "ASPARKINGAHEAD": "Parking Ahead",
    "ASSOSAHEAD": "Emergency Telephone Ahead",
    "ASSIGNALCAMERAS": "Traffic Signal Cameras",
    "ASHOSPITAL": "Hospital Ahead",
    "ASPHONEBEFORECROSSING": "Phone Before Crossing",
    "ASPARKUSEPHONE": "Park Here And Use Phone",
    "ASPHONEDIRECTION": "Telephone Direction",
    "ASPREMISES": "Premises Entry And Exit",
    "TSWAITHERE": "Wait Here",
    "TSJUNCTIONWAIT": "Junction Control Wait Here",
    "TSNEWLEVELCROSSING": "New Level Crossing Ahead",
    "MPRI": "Mpri", "MSEC": "Msec", "U64PRI": "Mpri", "U64SEC": "Msec", "MPED": "Mped", "MPBU": "Mpbu", "MCONT": "Mcont",
    "MCAM": "Mcam", "MNORTH": "Mnorth", "MPOLE": "Mpole", "MBRACKET": "Extension Bracket",
    "MSTARM": "Mast Arm", "HLOUVER": "HLouvers", "VLOUVER": "VLouvers", "MSTUNNEL": "TunnelHood",
    "MBOX": "Mbox", "MLBX": "Mlbx", "MPBX": "Mpbx", "MBOL": "Bollard", "MRAL": "Railing", "MLAMP": "Lamp Column",
    "MESP": "ESP", "MARW": "Marw", "M6ARW": "M6arw", "MDEA": "Mdea", "MGW": "Mgw",
    "MMERG": "Mmerg",
    "M9ARW": "M9arw", "MTURN": "Mturn", "MCYCLEARW": "Mcyclearw", "MBIKE": "Mbike",
    "MSLOW": "Mslow", "MKEEPCLEAR": "Mkeepclear", "MLOOK": "Mlook", "MEND": "Mend",
    "MCYCLESLOW": "Mcycleslow", "MSPEED": "Mspeed",
    "ROADNARROWS": "Road Narrows Ahead", "ROADWORKS": "Road Works Ahead",
    "DIRECTARROW": "Directional Arrow", "TMFPCLOSED": "Temporary Footway Closure",
    "TMPRIORITY": "Priority Over Oncoming Vehicles",
    "TMMOBILELANES": "Mobile Works Lanes Closed",
    "TMMOBILEKEEP": "Mobile Works Keep Right",
    "TMMAINTPLATE": "Maintenance Vehicle Plate",
    "TMLANEAVAIL": "Temporary Lane Availability",
    "TMLAYOUTLANES": "Temporary Layout Lane Restrictions",
    "TMLAYOUTREJOIN": "Temporary Layout Rejoin",
    "TMNOSTOPPING": "Temporary No Stopping",
    "TMCHECKLANE": "Check Point Lanes",
    "TMCHANGESAHEAD": "Changes Ahead",
    "TMPGIVEWAY": "Giveway to oncoming vehicles",
}

BOX_PLATES = ["", "NUT", "NLT", "NRT", "BO", "AHO", "TL", "TR", "EXB"]

# CAD's index colours. A setting is kept as "(number) name"; the Lisp reads the number.
COLOUR_NAMES = {1: "Red", 2: "Yellow", 3: "Green", 4: "Cyan", 5: "Blue", 6: "Magenta", 7: "White",
                8: "Dark Grey", 9: "Grey", 30: "Orange", 52: "Yellow Line"}
FIRST_COLOURS = {1: (255, 0, 0), 2: (255, 255, 0), 3: (0, 255, 0), 4: (0, 255, 255), 5: (0, 0, 255),
                 6: (255, 0, 255), 7: (255, 255, 255), 8: (65, 65, 65), 9: (128, 128, 128),
                 250: (51, 51, 51), 251: (80, 80, 80), 252: (105, 105, 105), 253: (130, 130, 130),
                 254: (190, 190, 190), 255: (255, 255, 255)}


def index_rgb(n):
    """(r, g, b) of index colour 1 to 255, as CADCraft shows it on its dark screen."""
    if n in FIRST_COLOURS:
        return FIRST_COLOURS[n]
    hue, shade = n // 10 - 1, n % 10            # 24 hues, 15 degrees apart, in ten shades
    top = (255, 204, 153, 127, 76)[shade // 2]
    low = top // 2 if shade % 2 else 0          # odd numbers are the paler ones
    def part(k):                                # 1 at the colour's own hue, 0 from 120 degrees away
        d = abs((hue - k + 12) % 24 - 12)
        return min(1.0, max(0.0, (8 - d) / 4.0))
    return tuple(int(low + (top - low) * part(k)) for k in (0, 8, 16))


def index_hex(n):
    return "#%02x%02x%02x" % index_rgb(n)


def colour_text(n):
    return "(%d) %s" % (n, COLOUR_NAMES[n]) if n in COLOUR_NAMES else "(%d)" % n


def colour_number(text):
    """The index colour in a setting: "(30) Orange", "(142)", "142" or "Orange"; None if there is none."""
    text = text.strip()
    m = re.match(r"\((\d+)\)", text) or re.match(r"(\d+)$", text)
    if m:
        n = int(m.group(1))
        return n if 1 <= n <= 255 else None
    return next((n for n, name in COLOUR_NAMES.items() if name.lower() == text.lower()), None)


def lisp_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


# --------------------------------------------------------------------------
#  Connection to CADCraft
# --------------------------------------------------------------------------

class Bridge:
    """One cadcraft-cli MCP bridge process, used from a worker thread."""

    def __init__(self, cli, connect):
        self.cli, self.connect = cli, connect
        self.p = None
        self.i = 0

    def _start(self):
        if not (os.path.exists(self.cli) or shutil.which(self.cli)):
            raise RuntimeError("cadcraft-cli was not found. Use the \u2630 menu, CADCraft location..., "
                               "to choose the CADCraft program.")
        self.p = subprocess.Popen([self.cli, "mcp", "--connect", self.connect, "--lazy"],
                                  creationflags=NO_WINDOW,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True)
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "mini-signals-ribbon", "version": VERSION}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.p.stdin.flush()

    def _rpc(self, method, params):
        self.i += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.i, "method": method,
                                       "params": params}) + "\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise ConnectionError("CADCraft bridge closed")
            r = json.loads(line)
            if r.get("id") == self.i:
                return r

    # the bridge's connection to CADCraft was dropped (Windows aborts or resets an idle one:
    # os error 10053 or 10054) and the call's reply lost
    LOST = re.compile(r"connection was aborted|connection was reset|connection reset|broken pipe|reply was lost|"
                      r"os error 1005[34]|bridge closed", re.I)

    def tool(self, name, retry=False, **args):
        """Call a CADCraft tool. retry: the call only reads, or doing it twice does no harm, so
        when the connection was lost, start the bridge again and make it once more."""
        try:
            return self._tool(name, args)
        except (RuntimeError, ConnectionError, OSError) as e:
            if not (retry and self.LOST.search(str(e))):
                raise
            self.close()
            self.p = None
            time.sleep(0.3)
            return self._tool(name, args)

    def _tool(self, name, args):
        if self.p is None or self.p.poll() is not None:
            self._start()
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

    def lisp(self, code, retry=False):
        return self.tool("execute", retry=retry, command="lisp", params={"code": code})

    def close(self):
        if self.p:
            try:
                self.p.terminate()
            except OSError:
                pass


class QuantitiesWindow(tk.Toplevel):
    """Quantities measured from the drawing (MSQuantities), priced with your own
    rates. The rates are kept for every drawing, the added items for this one.
    The sums are in Quantities.py; nothing is drawn. urban: only the Urban 64
    equipment, with its own ticks and added items; otherwise everything but it."""

    COLS = ("Item", "Type", "Quantity", "Unit", "Rate (\u00a3)", "Cost (\u00a3)")
    WIDTHS = (270, 230, 80, 50, 90, 110)

    def __init__(self, master, urban=False):
        super().__init__(master)
        self.app, self.urban = master, urban
        self.what = "Urban 64 Quantities and Cost" if urban else "Quantities and Cost"
        self.title(self.what)
        self.transient(master)
        self.measured, self.rows, self.at, self.heads = [], [], {}, {}
        self.off = set()                                       # the headings and lines unticked, for this drawing
        self.dwg = self.folder = ""
        self.unsaved = []
        self.entry = None
        self.set = master.settings.setdefault("quantities", {})
        self.rates = self.set.setdefault("rates", {})
        self.bind("<Escape>", lambda e: self.destroy())
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        f = ttk.Frame(self)
        f.grid(row=0, column=0, sticky="ew")
        self.summary = ttk.Label(f, text="Measuring the drawing...", padding=(8, 6, 8, 2))
        self.summary.pack(side="left")
        self.hide = ttk.Button(f, width=24, command=self.hide_unpriced)
        self.hide.pack(side="right", padx=8, pady=(6, 0))
        f, self.tv = tree(self, self.COLS, self.WIDTHS, height=20)
        st = ttk.Style(self)
        st.layout("Ticks.Treeview", st.layout("Treeview"))
        st.layout("Ticks.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
            ("Treeitem.image", {"side": "left", "sticky": ""})]})])       # no room left for a folding arrow
        self.boxes = tick_images(self)
        self.tv.configure(style="Ticks.Treeview", show="tree headings")
        self.tv.column("#0", width=30, minwidth=30, stretch=False)
        self.tv.heading("#0", image=self.boxes["on"], command=lambda: self.flip(""))
        f.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        for c in ("Quantity", self.COLS[4], self.COLS[5]):
            self.tv.heading(c, anchor="e")
            self.tv.column(c, anchor="e", stretch=False)
        self.tv.column("Unit", stretch=False)
        t = THEME
        self.tv.tag_configure("section", font=("TkDefaultFont", 10, "bold"))
        self.tv.tag_configure("norate", foreground="#e0a030" if t["bg"] < "#8" else "#a35f00")
        self.tv.tag_configure("out", foreground=t["fg_dim"])
        self.tv.bind("<Button-1>", self.pressed)
        self.tv.bind("<space>", lambda e: self.flip((self.tv.selection() or (None,))[0]))
        self.tv.bind("<Double-Button-1>", self.clicked)
        self.tv.bind("<Return>", lambda e: self.edit())
        self.tv.bind("<Delete>", lambda e: self.remove())
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Configure>"):
            self.tv.bind(ev, lambda e: self.close_entry(True), add="+")
        self.notes = ttk.Label(self, style="Hint.TLabel", justify="left", wraplength=860)
        self.notes.grid(row=2, column=0, sticky="w", padx=8)
        g = ttk.Frame(self)
        g.grid(row=3, column=0, sticky="e", padx=8, pady=(4, 0))
        self.pc, self.sums = {}, {}
        for i, (k, text) in enumerate((("items", "Items"), ("prelims", "Preliminaries (%)"),
                                       ("contingency", "Contingency (%)"), ("total", "Total, excluding VAT"))):
            ttk.Label(g, text=text).grid(row=i, column=0, sticky="e", padx=4)
            if k in ("prelims", "contingency"):
                self.pc[k] = tk.StringVar(value="%g" % self.set.get(k, 0))
                ttk.Entry(g, textvariable=self.pc[k], width=7, justify="right").grid(row=i, column=1, padx=4, pady=1)
                self.pc[k].trace_add("write", lambda *a: self.percent())
            self.sums[k] = ttk.Label(g, width=16, anchor="e")
            self.sums[k].grid(row=i, column=2, sticky="e")
        self.sums["total"].configure(font=("TkDefaultFont", 11, "bold"))
        b = ttk.Frame(self)
        b.grid(row=4, column=0, pady=6)
        for text, cmd in (("Set rate...", self.edit), ("Add item...", self.add), ("Remove item", self.remove),
                          ("Measure again", self.run), ("Load rates...", self.load_rates),
                          ("Save rates...", self.save_rates), ("Save as CSV...", self.export),
                          ("Save as PDF...", self.pdf), ("Close", self.destroy)):
            ttk.Button(b, text=text, command=cmd).pack(side="left", padx=3)
        self.geometry("+%d+%d" % (master.winfo_rootx() + 60, master.winfo_rooty() + 40))
        theme_tk(self)
        self.run()

    # --- measuring ----------------------------------------------------------
    def run(self):
        self.close_entry(True)
        self.summary.configure(text="Measuring the drawing...")
        path = os.path.join(ROOT, "CADCraft", "ms-quantities.csv")
        runner = self.app.runner

        def job():
            try:
                runner.bridge.tool("cancel")
                runner.prepare()
                try:
                    os.remove(path)
                except OSError:
                    pass
                r = runner.bridge.lisp('(ms-qty-for "%s")' % ("ONLY" if self.urban else "NOT"))
                if isinstance(r, dict) and r.get("error"):
                    raise RuntimeError("Quantities: " + r["error"])
                got = QT.read(path, SB.OUT_DIR, SB.layout, SB.describe)
            except Exception:
                self.after(0, lambda: self.winfo_exists() and self.summary.configure(
                    text="The drawing could not be measured: see the message at the foot of the ribbon."))
                raise
            self.after(0, lambda: self.show(*got))
        runner.submit(job, "Measured the drawing")

    def show(self, dwg, folder, rows, notes):
        if not self.winfo_exists():
            return
        if folder and not self.folder and self.unsaved:      # saved since: its items go with it
            self.dwg, self.folder = dwg, folder
            self.set_extras(self.extras() + self.unsaved)
        if folder and not self.folder and dwg and self.off:
            self.dwg, self.folder = dwg, folder
            self.keep_ticks()
        if dwg != self.dwg or folder:
            self.unsaved, self.off = [], set()
        self.dwg, self.folder, self.measured = dwg, folder, rows
        if folder:
            self.off = set(self.set.get("left_out", {}).get(os.path.join(folder, dwg), []))
        hint = ["Double-click a line to type its rate; Enter goes on to the next line. Rates are your own and are kept "
                "for every drawing; added items belong to this drawing.",
                "Untick a line, or a heading for all of its lines, to leave it out of the report and the total. The box at "
                "the top is for everything."]
        hint.append("Only the Urban 64 equipment is counted here." if self.urban else
                    "Urban 64 equipment is left out: it has its own button.")
        if not folder:
            hint.append("This drawing is not saved yet: items you add are lost when this window closes.")
        if any(r.info for r in rows):
            hint.append("Lines marked * measure again what other lines count: price one or the other, not both.")
        self.notes.configure(text="\n".join(hint + notes))
        self.fill()

    def where(self):
        """What this list's ticks and added items are kept under: the drawing, and which of its two lists."""
        return os.path.join(self.folder, self.dwg) + ("|Urban 64" if self.urban else "")

    # --- the added items, kept for each drawing -------------------------------
    def extras(self):
        """This drawing's added items, for reading. Those of a drawing not saved yet are
        in self.unsaved: its name (Drawing1) will be another drawing's tomorrow."""
        if not self.folder:
            return self.unsaved
        return self.set.get("extras", {}).get(self.where(), [])

    def set_extras(self, items):
        if self.folder:
            every = self.set.setdefault("extras", {})
            every.pop(self.where(), None)
            if items:
                every[self.where()] = items
            save_ribbon_settings(self.app.settings)
        else:
            self.unsaved = items
        self.fill()

    # --- what goes in the report ------------------------------------------------
    def report_rows(self):
        return QT.reported(self.rows, self.rates, self.off, self.set.get("priced", False))

    def keep_ticks(self):
        if self.folder:
            every, k = self.set.setdefault("left_out", {}), self.where()
            every.pop(k, None)
            if self.off:
                every[k] = sorted(self.off)
        save_ribbon_settings(self.app.settings)

    def flip(self, iid):
        """Change the tick of a line, of a heading, or of everything (""). """
        self.close_entry(True)
        if iid in self.at:
            r = self.at[iid]
            if self.set.get("priced") and QT.rate_of(r, self.rates) is None:
                self.app.set_status("%s has no rate, so it is hidden. Give it a rate, or press Show lines with no rate" % r.item, False)
                return "break"
            QT.flip(self.rows, self.off, r)
        elif iid in self.heads:
            QT.flip_all(self.rows, self.off, {self.heads[iid]})
        elif iid == "" and self.rows:
            QT.flip_all(self.rows, self.off, {r.section for r in self.rows})
        else:
            return "break"
        self.keep_ticks()
        self.fill(iid)
        return "break"

    def hide_unpriced(self):
        """Leave the lines with no rate out of the report, or put them back."""
        self.close_entry(True)
        self.set["priced"] = not self.set.get("priced", False)
        save_ribbon_settings(self.app.settings)
        self.fill()

    def pressed(self, e):
        if self.tv.identify_region(e.x, e.y) in ("tree", "cell") and self.tv.identify_column(e.x) == "#0":
            iid = self.tv.identify_row(e.y)
            return self.flip(iid) if iid else None

    # --- the list -------------------------------------------------------------
    def fill(self, select=None):
        top = self.tv.yview()[0]
        self.rows = QT.in_order(self.measured + [
            QT.Row(QT.EXTRA, i, x["item"], "", x["qty"], x["unit"], extra=x) for i, x in enumerate(self.extras())])
        self.tv.delete(*self.tv.get_children())
        self.at, self.heads, sec, priced = {}, {}, None, self.set.get("priced", False)
        self.hide.configure(text="Show lines with no rate" if priced else "Hide lines with no rate")
        inside = {id(r) for r in self.report_rows()}

        def box(rows):
            n = sum(id(x) in inside for x in rows)
            return self.boxes["on" if n == len(rows) else "some" if n else
                              "no" if any(QT.ticked(x, self.off) for x in rows) else "off"]
        self.tv.heading("#0", image=box(self.rows))
        for i, r in enumerate(self.rows):
            if r.section != sec:
                sec = r.section
                mine = [x for x in self.rows if x.section == sec]
                costs = [QT.cost_of(x, self.rates) for x in mine if id(x) in inside]
                costs = [c for c in costs if c is not None]
                self.heads["h%d" % i] = sec
                self.tv.insert("", "end", iid="h%d" % i, image=box(mine), tags=("section",) if any(id(x) in inside for x in mine)
                               else ("section", "out"), values=(sec, "", "", "", "", QT.money(sum(costs)) if costs else ""))
            rate = QT.rate_of(r, self.rates)
            iid = "r%d" % i
            self.at[iid] = r
            self.tv.insert("", "end", iid=iid, image=box([r]), tags=("out" if id(r) not in inside else "priced" if r.info else "norate" if rate is None else "priced",),
                           values=("   " + r.item + (" *" if r.info else ""), r.kind, r.text, QT.UNITS.get(r.unit, r.unit),
                                   QT.money(rate) if rate is not None else "" if r.info else "no rate",
                                   QT.money(QT.cost_of(r, self.rates))))
        self.tv.yview_moveto(top)
        if select and self.tv.exists(select):
            self.tv.selection_set(select)
            self.tv.focus(select)
            self.tv.see(select)
        self.add_up()

    def percents(self):
        """The two percentages; one that is not a number counts as nothing (and is flagged)."""
        out, bad = [], False
        for k in ("prelims", "contingency"):
            try:
                out.append(QT.number(self.pc[k].get().replace("%", "")) or 0.0)
            except ValueError:
                out.append(0.0)
                bad = True
        return out[0], out[1], bad

    def percent(self):
        p, c, bad = self.percents()
        if not bad:
            self.set["prelims"], self.set["contingency"] = p, c
            save_ribbon_settings(self.app.settings)
        self.add_up()

    def add_up(self):
        p, c, bad = self.percents()
        rows = self.report_rows()
        t = QT.totals(rows, self.rates, p, c)
        for k, lab in self.sums.items():
            lab.configure(text="\u00a3" + QT.money(t[k]))
        if not self.rows:
            text = "Nothing to measure on this drawing yet."
        else:
            text = "%s: %d line(s)." % (self.dwg or "Unsaved drawing", len(self.rows))
            if len(rows) < len(self.rows):
                text += "  %d left out of the report." % (len(self.rows) - len(rows))
            if t["missing"]:
                text += "  %d have no rate and are not in the total." % t["missing"]
            elif rows:
                text += "  Every line in the report has a rate."
        if bad:
            text += "  A percentage is not a number and counts as 0."
        self.summary.configure(text=text)

    # --- rates, typed in the list -----------------------------------------------
    def clicked(self, e):
        if self.tv.identify_column(e.x) == "#0":               # two quick presses on a tick box
            self.pressed(e)
            return "break"
        iid = self.tv.identify_row(e.y)
        if iid in self.at:
            self.edit(iid)
        return "break"

    def edit(self, iid=None):
        """Open a box over the rate of the line (an added item: its own window)."""
        self.close_entry(True)
        iid = iid or (self.tv.selection() or ("",))[0]
        if iid not in self.at:
            if self.rows:
                messagebox.showinfo(self.what, "Choose a line in the list first.", parent=self)
            return
        r = self.at[iid]
        if r.extra is not None:
            self.add(r.extra)
            return
        self.tv.selection_set(iid)
        self.tv.focus(iid)
        self.tv.see(iid)
        self.update_idletasks()
        box = self.tv.bbox(iid, self.COLS[4])
        if not box:
            return
        v = QT.rate_of(r, self.rates)
        self.entry = tk.Entry(self.tv, justify="right")
        self.entry.ms_iid = iid
        self.entry.insert(0, "" if v is None else "%.2f" % v)
        self.entry.select_range(0, "end")
        self.entry.place(x=box[0], y=box[1], width=box[2], height=box[3])
        theme_tk(self.entry)
        self.entry.focus_set()
        self.entry.bind("<Return>", lambda e: self.next_rate())
        self.entry.bind("<KP_Enter>", lambda e: self.next_rate())
        self.entry.bind("<Escape>", lambda e: (self.close_entry(False), "break")[1])
        self.entry.bind("<FocusOut>", lambda e: self.close_entry(True))

    def close_entry(self, keep):
        """Put the rate box away; keep: store what was typed. False when it is not a number."""
        e, self.entry = self.entry, None
        if e is None:
            return True
        text, iid = e.get(), e.ms_iid
        e.destroy()
        if not keep:
            return True
        r = self.at[iid]
        try:
            v = QT.rate(text)
        except ValueError:
            self.app.set_status("%s is not a rate: type a number such as 125.50" % text, True)
            return False
        if v != self.rates.get(r.key):
            if v is None:
                self.rates.pop(r.key, None)
            else:
                self.rates[r.key] = v
            save_ribbon_settings(self.app.settings)
            self.fill(iid)
        return True

    def next_rate(self):
        iid = self.entry.ms_iid
        if not self.close_entry(True):
            self.edit(iid)
            return "break"
        ids = [k for k, r in self.at.items() if r.extra is None]
        i = ids.index(iid) + 1
        if i < len(ids):
            self.edit(ids[i])
        else:
            self.tv.focus_set()
        return "break"

    # --- added items --------------------------------------------------------------
    def add(self, old=None):
        """Type an item the drawing does not hold (or change one): traffic management, a day's work..."""
        self.close_entry(True)
        w = tk.Toplevel(self)
        w.title("Change item" if old else "Add item")
        w.transient(self)
        vals = {}
        for i, (k, text, v) in enumerate((("item", "Item", ""), ("qty", "Quantity", "1"), ("unit", "Unit", "No."),
                                          ("rate", "Rate (\u00a3)", ""))):
            ttk.Label(w, text=text).grid(row=i, column=0, sticky="e", padx=8, pady=3)
            if old and old.get(k) is not None:
                v = "%g" % old[k] if k == "qty" else "%.2f" % old[k] if k == "rate" else old[k]
            vals[k] = tk.StringVar(value=v)
            e = ttk.Entry(w, textvariable=vals[k], width=40 if k == "item" else 12)
            e.grid(row=i, column=1, sticky="w", padx=8, pady=3)
            if not i:
                e.focus_set()

        def ok():
            try:
                q, rate = QT.number(vals["qty"].get()), QT.rate(vals["rate"].get())
            except ValueError as err:
                messagebox.showwarning(self.what, "%s is not a number." % err, parent=w)
                return
            name = vals["item"].get().strip()
            if not name or not q:
                messagebox.showwarning(self.what, "Give the item a name and a quantity.", parent=w)
                return
            new = {"item": name, "qty": q, "unit": vals["unit"].get().strip() or "No.", "rate": rate}
            if old and old.get("out"):
                new["out"] = True
            items = [new if x is old else x for x in self.extras()] if old else self.extras() + [new]
            w.destroy()
            self.set_extras(items)
        b = ttk.Frame(w)
        b.grid(row=4, column=0, columnspan=2, pady=6)
        ttk.Button(b, text="OK", command=ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=w.destroy).pack(side="left", padx=4)
        w.bind("<Return>", lambda e: ok())
        w.bind("<Escape>", lambda e: w.destroy())
        w.geometry("+%d+%d" % (self.winfo_rootx() + 80, self.winfo_rooty() + 80))
        theme_tk(w)

    def remove(self):
        r = self.at.get((self.tv.selection() or ("",))[0])
        if r is None or r.extra is None:
            messagebox.showinfo(self.what, "Choose an item you added (under %s). A measured line goes when "
                                "it is no longer on the drawing." % QT.EXTRA, parent=self)
            return
        self.set_extras([x for x in self.extras() if x is not r.extra])

    # --- files ----------------------------------------------------------------------
    def name(self, what):
        return what + (" - " + os.path.splitext(self.dwg)[0] if self.dwg else "")

    def load_rates(self):
        self.close_entry(True)
        path = filebox.open_file(self, "Load rates", filebox.CSV, self.set.get("folder", ""))
        if not path:
            return
        try:
            new, bad = QT.read_rates(path)
        except (OSError, csv.Error) as e:
            messagebox.showwarning("Load rates", "Could not read %s:\n%s" % (path, e), parent=self)
            return
        if new:
            self.rates.update(new)
            self.set["folder"] = os.path.dirname(path)
            save_ribbon_settings(self.app.settings)
            self.fill()
        messagebox.showinfo("Load rates", "%d rate(s) loaded; your other rates are as they were.%s" % (
            len(new), "\n\nNot understood: line(s) %s." % ", ".join(map(str, bad[:20])) if bad else ""), parent=self)

    def save_rates(self):
        """The rates as a CSV to fill in or share: this drawing's lines, then the others held."""
        self.close_entry(True)
        self.saved(save_csv(self, "Save rates", "Mini Signals rates", QT.rate_rows(self.rows, self.rates), self.set.get("folder", "")), True)

    def saved(self, path, rates=False):
        """Say so, and remember where the rates are kept; the rest starts beside the drawing."""
        if path:
            if rates:
                self.set["folder"] = os.path.dirname(path)
                save_ribbon_settings(self.app.settings)
            self.app.set_status("Saved " + os.path.basename(path), False)

    def something(self):
        """Whether there is anything for the report; says so if it has all been left out."""
        self.close_entry(True)
        if self.rows and not self.report_rows():
            messagebox.showinfo(self.what, "Every line is left out of the report. Tick the ones you want in it%s."
                                % (", or press Show lines with no rate" if self.set.get("priced") else ""), parent=self)
        return bool(self.report_rows())

    def export(self):
        if self.something():
            p, c, _bad = self.percents()
            self.saved(save_csv(self, "Save the quantities", self.name(self.what),
                                QT.table(self.report_rows(), self.rates, p, c), self.folder))

    def pdf(self):
        if not self.something():
            return
        path = filebox.save_file(self, "Save the quantities", filebox.PDF, self.name(self.what), self.folder)
        if not path:
            return
        try:
            self.report(path)
        except OSError as e:
            messagebox.showwarning(self.what, "Could not write %s:\n%s\n\nIs it open in another program?"
                                   % (path, e), parent=self)
            return
        self.saved(path)

    def report(self, path):
        p, c, _bad = self.percents()
        shown = self.report_rows()
        t = QT.totals(shown, self.rates, p, c)
        rep = PdfReport(self.what, os.path.splitext(self.dwg)[0] if self.dwg else "Unsaved drawing")
        rep.heading(self.what, 18)
        rep.para("Drawing: %s.   Date: %s." % (self.dwg or "not saved", time.strftime("%d/%m/%Y")))
        rep.para("Measured from the drawing by Mini Signals. The rates are the user's own. An estimate only: check the "
                 "quantities before they are used for ordering or in a contract.", 9)
        if t["missing"]:
            rep.para("%d line(s) have no rate and are not in the total." % t["missing"], 9.5, True)
        for sec, rows in itertools.groupby(shown, key=lambda r: r.section):
            rows = list(rows)
            costs = [x for x in (QT.cost_of(r, self.rates) for r in rows) if x is not None]
            rep.heading(sec, 11)
            lines = [[r.item + (" *" if r.info else ""), r.kind, r.text, QT.UNITS.get(r.unit, r.unit),
                      QT.money(QT.rate_of(r, self.rates)) or ("" if r.info else "no rate"),
                      QT.money(QT.cost_of(r, self.rates))] for r in rows]
            if costs:
                lines.append(["Section total", "", "", "", "", QT.money(sum(costs))])
            rep.table(["Item", "Type", "Quantity", "Unit", "Rate (\u00a3)", "Cost (\u00a3)"], lines,
                      [165, 145, 50, 35, 55, 65], right=(2, 4, 5))
        if any(r.info for r in shown):
            rep.para("* measures again what other lines count.", 8.5)
        rep.need(115)                                          # the total stays on one page
        rep.heading("Total", 11)
        rep.table(["", "\u00a3"], [["Items", QT.money(t["items"])], ["Preliminaries, %g%%" % p, QT.money(t["prelims"])],
                                   ["Contingency, %g%%" % c, QT.money(t["contingency"])],
                                   ["Total, excluding VAT", QT.money(t["total"])]], [200, 90], 9.5, right=(1,))
        rep.save(path)


class Runner:
    """Runs CADCraft jobs one at a time off the Tk thread."""

    def __init__(self, bridge, status):
        self.bridge, self.status = bridge, status
        self.q = queue.Queue()
        self.after_run = None
        self.last, self.on_command = None, None         # the last run_command, for the Repeat button, and who to tell
        threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, fn, label):
        self.q.put((fn, label))

    def _loop(self):
        while True:
            fn, label = self.q.get()
            if label is None:       # a background look at CADCraft: say nothing
                try:
                    fn()
                except Exception:
                    self.bridge.close()
                    self.bridge.p = None
                continue
            try:
                fn()
                self.status(label, False)
            except Exception as e:  # report and carry on
                msg = str(e)
                if "Connection refused" in msg or "closed" in msg or "connect" in msg.lower():
                    msg = "Cannot reach CADCraft on " + self.bridge.connect + \
                          ". Start it with --control " + self.bridge.connect.split(":")[-1]
                self.status(msg, True)
                self.bridge.close()
                self.bridge.p = None

    # --- jobs ---------------------------------------------------------
    def ready(self):
        """Whether CADCraft has everything prepare() sets up, asked all at once: each call takes it about 0.06 s,
        and this is before every button's command. It sets today's date too, as Lisp has none."""
        stamp = str(int(os.path.getmtime(LSP)))
        v = self.bridge.lisp('(progn (setq *ms-today* "%s") (if (and (boundp (quote c:Mpri)) c:Mpri (= *MS-LSP-STAMP* "%s") '
                             '(>= (length *ms-hex-pool*) 20) (tblsearch "STYLE" %s) (tblsearch "STYLE" %s)) "Y" "N"))'
                             % (time.strftime("%d/%m/%Y"), stamp, lisp_str(STYLE), lisp_str(BOLD_STYLE)))
        return isinstance(v, dict) and '"Y"' in str(v.get("value"))

    def prepare(self):
        b = self.bridge
        try:
            if self.ready():
                return
        except RuntimeError:            # a command is running, or the connection was lost: the long way sees to it
            pass
        try:
            v = b.lisp('(if (and (boundp (quote c:Mpri)) c:Mpri) "Y" "N")', retry=True)
        except RuntimeError as e:
            if "already running" not in str(e):
                raise
            b.tool("cancel")
            v = b.lisp('(if (and (boundp (quote c:Mpri)) c:Mpri) "Y" "N")')
        stamp = str(int(os.path.getmtime(LSP)))
        if '"Y"' in str(v.get("value")):
            v = b.lisp('(if (= *MS-LSP-STAMP* "%s") "Y" "N")' % stamp)
        if '"Y"' not in str(v.get("value")):
            b.lisp("(setq *MS-ROOT* %s)" % lisp_str(ROOT.replace("\\", "/")))
            r = b.lisp("(load %s)" % lisp_str(LSP))
            if r.get("error"):
                raise RuntimeError("Loading MiniSignals.lsp: " + r["error"])
            b.lisp('(setq *MS-LSP-STAMP* "%s")' % stamp)
        # CADCraft's Lisp has no random function (Windows has no /proc UUID either):
        # keep it supplied with random names for the MS-XXXXXXXXX combined blocks
        names = " ".join('"%09X"' % random.getrandbits(36) for _ in range(50))
        b.lisp("(if (< (length *ms-hex-pool*) 20) (setq *ms-hex-pool* (append *ms-hex-pool* (list %s))))"
               % names)
        v = b.lisp('(if (tblsearch "STYLE" %s) "Y" "N")' % lisp_str(STYLE))
        if '"Y"' not in str(v.get("value")):
            b.tool("execute", command="style", params={"name": STYLE, "font": "arial.ttf",
                                                       "current": False})
        b.lisp('(setq *ms-today* "%s")' % time.strftime("%d/%m/%Y"))   # Lisp has no date
        v = b.lisp('(if (tblsearch "STYLE" %s) "Y" "N")' % lisp_str(BOLD_STYLE))
        if '"Y"' not in str(v.get("value")):
            b.tool("execute", command="style", params={"name": BOLD_STYLE, "font": "arialbd.ttf",
                                                       "current": False})

    def send_line(self, text):
        """Answer the current CADCraft prompt (text, or Enter when empty)."""
        self.submit(lambda: self.bridge.tool("command_line", text=text),
                    "Sent %s to CADCraft" % (text if text else "Enter"))

    def cancel(self):
        self.submit(lambda: self.bridge.tool("cancel"), "Cancelled")

    def remember(self, *run):
        """Keep what run_command needs to do this again."""
        self.last = run
        if self.on_command:
            self.on_command()

    def run_command(self, cmd, pre_lisp=None, keep_tables=False, keep_type=None):
        self.remember(cmd, pre_lisp, keep_tables, keep_type)
        if self.after_run:
            self.after_run()
        def job():
            sel = []
            if keep_tables or keep_type:      # the cancel below would clear what is selected
                r = self.bridge.tool("query_entities", type=keep_type or "Table", selected=True)
                sel = [e["handle"] for e in r.get("entities", [])]
            self.bridge.tool("cancel")
            self.prepare()
            if pre_lisp:
                self.bridge.lisp(pre_lisp)
            if sel:
                self.bridge.tool("execute", command="select", params={"handles": sel})
            self.bridge.tool("command_line", text=cmd)
        self.submit(job, cmd)


# --------------------------------------------------------------------------
#  Settings file
# --------------------------------------------------------------------------

def read_settings(path=XML):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    return text, re.findall(r"<(\w+)>([^<]*)</\1>", text)


def write_settings(values):
    text, _ = read_settings()
    for k, v in values.items():
        v = v.replace("&", "&amp;").replace("<", "&lt;")
        if not re.search(r"<%s>" % k, text):
            text = re.sub(r"(\s*)</MiniSignals>", lambda m: "\n    <%s>%s</%s>%s</MiniSignals>" % (k, v, k, m.group(1)),
                          text, count=1)
            continue
        text = re.sub(r"<%s>[^<]*</%s>" % (k, k), lambda m: "<%s>%s</%s>" % (k, v, k), text, count=1)
    with open(XML, "w", encoding="utf-8") as f:
        f.write(text)


def get_setting(key, default=""):
    for k, v in read_settings()[1]:
        if k == key:
            return v
    return default


# --------------------------------------------------------------------------
#  UI helpers
# --------------------------------------------------------------------------

class Tooltip:
    def __init__(self, widget, text):
        self.w, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)
        widget.bind("<ButtonPress>", self.hide)

    def show(self, _e=None):
        if self.tip:
            return
        x = self.w.winfo_rootx() + 10
        y = self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry("+%d+%d" % (x, y))
        # the ribbon keeps itself on top; on Windows the tip must too, or it sits behind it
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=self.text, justify="left", wraplength=420, background=THEME["tip"], foreground=THEME["fg"],
                 relief="solid", borderwidth=1, padx=6, pady=3).pack()
        self.tip.lift()

    def hide(self, _e=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


_image_cache = {}


def load_image(path, size):
    """A Tk image of a PNG no bigger than size. Uses Pillow when it is installed,
    otherwise Tk's own PNG support (shrunk by whole steps)."""
    key = (path, size)
    if key in _image_cache:
        return _image_cache[key]
    img = None
    if os.path.exists(path):
        if Image:
            try:
                im = Image.open(path).convert("RGBA")
                im.thumbnail((size, size), Image.LANCZOS)
                img = ImageTk.PhotoImage(im)
            except (OSError, ValueError):
                img = None
        if img is None:
            try:
                img = tk.PhotoImage(file=path)
                step = -(-max(img.width(), img.height()) // size)   # ceiling division
                if step > 1:
                    img = img.subsample(step)
            except tk.TclError:
                img = None
    _image_cache[key] = img
    return img


def block_states():
    with open(os.path.join(HERE, "Blocks", "states.json")) as f:
        return json.load(f)


# --------------------------------------------------------------------------
#  Themes (dark is CADCraft's own interface colours)
# --------------------------------------------------------------------------

THEMES = {
    "dark": {"bg": "#3c4452", "bar": "#313844", "tab": "#313844", "tab_on": "#4e5a6e",
             "field": "#2b313b", "fg": "#f0f0f0", "fg_dim": "#aab2bf", "border": "#4e5a6e",
             "accent": "#3c7fe1", "hover": "#4e5a6e", "button": "#4e5a6e",
             "icon": "#c3cad5", "icon_hover": "#dde2ea",          # tile behind dark icons
             "icon_dark": "#313844", "icon_dark_hover": "#4e5a6e",  # tile behind white icons
             "tip": "#313844"},
    "light": {"bg": "#f0f2f5", "bar": "#e1e5ea", "tab": "#e1e5ea", "tab_on": "#ffffff",
              "field": "#ffffff", "fg": "#1f2329", "fg_dim": "#5f6b7a", "border": "#c3c9d1",
              "accent": "#3c7fe1", "hover": "#d5dbe3", "button": "#e1e5ea",
              "icon": "#f0f2f5", "icon_hover": "#d5dbe3",
              "icon_dark": "#3c4452", "icon_dark_hover": "#4e5a6e",
              "tip": "#ffffe0"},
}
THEME = dict(THEMES["light"])


def apply_style(root, name):
    """Set the ttk style and Tk option defaults for a theme."""
    THEME.clear()
    THEME.update(THEMES.get(name, THEMES["light"]))
    t = THEME
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=t["bg"], foreground=t["fg"], fieldbackground=t["field"],
                 bordercolor=t["border"], lightcolor=t["bg"], darkcolor=t["bg"], troughcolor=t["bar"],
                 selectbackground=t["accent"], selectforeground="#ffffff", insertcolor=t["fg"],
                 focuscolor=t["accent"])
    st.configure("TNotebook", background=t["bar"], borderwidth=0, tabmargins=(0, 0, 0, 0))
    st.configure("TNotebook.Tab", background=t["tab"], foreground=t["fg_dim"], padding=(8, 2),
                 bordercolor=t["bar"], lightcolor=t["tab"])
    st.map("TNotebook.Tab", background=[("selected", t["tab_on"]), ("active", t["hover"])],
           foreground=[("selected", t["fg"]), ("active", t["fg"])],
           lightcolor=[("selected", t["accent"])])
    # the ribbon's own tab bar (two lines of tab names) over a notebook with no tabs
    st.layout("Bare.TNotebook.Tab", [])
    st.configure("Bare.TNotebook", background=t["bar"], borderwidth=0, tabmargins=(0, 0, 0, 0))
    st.configure("Tab.Toolbutton", background=t["tab"], foreground=t["fg_dim"], padding=(8, 1),
                 borderwidth=0, relief="flat", focuscolor=t["tab"])
    st.map("Tab.Toolbutton", background=[("selected", t["tab_on"]), ("active", t["hover"])],
           foreground=[("selected", t["fg"]), ("active", t["fg"])])
    st.configure("TabBar.TFrame", background=t["bar"])
    st.configure("TButton", background=t["button"], foreground=t["fg"], padding=(8, 2))
    st.map("TButton", background=[("pressed", t["accent"]), ("active", t["hover"])])
    for w in ("TCheckbutton", "TRadiobutton"):
        st.configure(w, background=t["bg"], foreground=t["fg"], indicatorbackground=t["field"],
                     indicatorforeground=t["fg"], upperbordercolor=t["border"], lowerbordercolor=t["border"])
        st.map(w, background=[("active", t["bg"])],
               indicatorbackground=[("selected", t["accent"]), ("active", t["hover"])])
    st.configure("TEntry", fieldbackground=t["field"], foreground=t["fg"])
    st.map("TEntry", fieldbackground=[("disabled", t["bg"])], foreground=[("disabled", t["fg_dim"])])
    st.configure("TCombobox", fieldbackground=t["field"], foreground=t["fg"], background=t["button"],
                 arrowcolor=t["fg"])
    st.map("TCombobox", fieldbackground=[("readonly", t["field"])], foreground=[("readonly", t["fg"])])
    st.configure("TSpinbox", fieldbackground=t["field"], foreground=t["fg"], background=t["button"],
                 arrowcolor=t["fg"])
    st.map("TSpinbox", fieldbackground=[("readonly", t["field"])], foreground=[("readonly", t["fg"])])
    st.configure("TLabelframe", background=t["bg"], bordercolor=t["border"])
    st.configure("TLabelframe.Label", background=t["bg"], foreground=t["fg"])
    st.configure("Hint.TLabel", foreground=t["fg_dim"])
    st.configure("TScrollbar", background=t["button"], arrowcolor=t["fg"], troughcolor=t["bar"])
    st.configure("Vertical.TScrollbar", background=t["button"], arrowcolor=t["fg"], troughcolor=t["bar"],
                 bordercolor=t["border"], lightcolor=t["button"], darkcolor=t["button"])
    st.map("Vertical.TScrollbar", background=[("active", t["hover"])])
    st.configure("Treeview", background=t["field"], fieldbackground=t["field"], foreground=t["fg"],
                 bordercolor=t["border"], rowheight=20)
    st.map("Treeview", background=[("selected", t["accent"])], foreground=[("selected", "#ffffff")])
    st.configure("Treeview.Heading", background=t["button"], foreground=t["fg"], bordercolor=t["border"])
    st.map("Treeview.Heading", background=[("active", t["hover"])])
    root.option_add("*TCombobox*Listbox.background", t["field"])
    root.option_add("*TCombobox*Listbox.foreground", t["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", t["accent"])
    root.option_add("*Menu.background", t["bar"])
    root.option_add("*Menu.foreground", t["fg"])
    root.option_add("*Menu.activeBackground", t["accent"])
    root.option_add("*Menu.activeForeground", "#ffffff")


def theme_tk(w):
    """Colour plain Tk widgets (ttk ones follow the style) in w and below."""
    t = THEME
    cls = w.winfo_class()
    try:
        if cls in ("Tk", "Toplevel", "Frame", "Canvas"):
            w.configure(background=t["bg"])
        elif cls == "Button":
            if getattr(w, "ms_swatch", False):
                w.configure(highlightbackground=t["bg"])
            elif getattr(w, "ms_icon", None) == "white":
                w.configure(background=t["icon_dark"], activebackground=t["icon_dark_hover"])
            elif getattr(w, "ms_icon", None) == "normal":
                w.configure(background=t["icon"], activebackground=t["icon_hover"])
            elif getattr(w, "ms_icon", None) == "found":    # an icon with its name beside it
                w.configure(background=t["icon"], foreground="#1f2329", activebackground=t["icon_hover"], activeforeground="#1f2329")
            elif getattr(w, "ms_selected", False):
                w.configure(background=t["accent"], foreground="#ffffff", activebackground=t["accent"])
            else:
                w.configure(background=t["button"], foreground=t["fg"], activebackground=t["hover"],
                            activeforeground=t["fg"], highlightbackground=t["bg"])
        elif cls == "Menubutton":
            w.configure(background=t["bar"], foreground=t["fg"], activebackground=t["hover"],
                        activeforeground=t["fg"])
        elif cls == "Menu":
            w.configure(background=t["bar"], foreground=t["fg"], activebackground=t["accent"],
                        activeforeground="#ffffff", selectcolor=t["fg"])
        elif cls == "Listbox":
            w.configure(background=t["field"], foreground=t["fg"], selectbackground=t["accent"],
                        selectforeground="#ffffff", highlightbackground=t["border"])
        elif cls == "Label" and getattr(w, "ms_bar", False):
            w.configure(background=t["bar"])
        elif cls == "Label" and not getattr(w, "ms_keep", False):
            w.configure(background=t["bg"], foreground=t["fg"])
    except tk.TclError:
        pass
    for c in w.winfo_children():
        theme_tk(c)


# --------------------------------------------------------------------------
#  Dialogs
# --------------------------------------------------------------------------

class StatePicker(tk.Toplevel):
    """Thumbnail grid of a dynamic block's types."""

    def __init__(self, master, base, states, on_pick):
        super().__init__(master)
        self.title(base)
        self.transient(master)
        self.on_pick = on_pick
        self.bind("<Escape>", lambda e: self.destroy())
        cols = 4 if len(states) > 6 else max(1, min(len(states), 3))
        for i, s in enumerate(states):
            img = load_image(os.path.join(PREVIEWS, "States", "%s-%s.png" % (base, s)), 80)
            b = tk.Button(self, text=s, image=img, compound="top", width=110, wraplength=105,
                          command=lambda s=s: self.pick(s))
            b.grid(row=i // cols, column=i % cols, padx=3, pady=3, sticky="nsew")
        self.update_idletasks()
        x = master.winfo_pointerx() - 40
        y = master.winfo_pointery() + 10
        self.geometry("+%d+%d" % (x, y))
        theme_tk(self)
        self.focus_force()

    def pick(self, s):
        self.destroy()
        self.on_pick(s)


class OptionPicker(tk.Toplevel):
    """A small window of icon buttons, one per option of a ribbon button."""

    def __init__(self, master, title, options, on_pick):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        self.bind("<Escape>", lambda e: self.destroy())
        for i, o in enumerate(options):
            img = load_image(os.path.join(ICONS, o.get("icon") or ""), 64)
            b = tk.Button(self, text=o.get("text", ""), image=img, compound="top", width=96,
                          command=lambda o=o: self.pick(o))
            b.image = img
            b.grid(row=0, column=i, padx=3, pady=3, sticky="nsew")
            if o.get("help"):
                Tooltip(b, o["help"])
        self.update_idletasks()
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.focus_force()

    def pick(self, o):
        self.destroy()
        self.on_pick(o)


class PoleHeadPicker(tk.Toplevel):
    """Choose the pole type and the head type for Mphp / Mphs."""

    def __init__(self, master, head, states, last, on_pick):
        super().__init__(master)
        self.title("Pole with " + ("Primary" if head == "Mpri" else "Secondary") + " Head")
        self.transient(master)
        self.on_pick, self.head = on_pick, head
        self.choice = {}
        self.buttons = {}
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        for row, (base, title) in enumerate([("Mpole", "Pole"), (head, "Signal head")]):
            lf = ttk.LabelFrame(self, text=title, padding=4)
            lf.grid(row=row, column=0, sticky="ew", padx=6, pady=4)
            opts = states[base]["states"]
            self.choice[base] = last.get(base) if last.get(base) in opts else opts[0]
            for i, st in enumerate(opts):
                img = load_image(os.path.join(PREVIEWS, "States", "%s-%s.png" % (base, st)), 72)
                b = tk.Button(lf, text=st, image=img, compound="top", width=100, wraplength=95,
                              command=lambda b_=base, s_=st: self.select(b_, s_))
                b.bind("<Double-Button-1>", lambda e, b_=base, s_=st: (self.select(b_, s_), self.ok()))
                b.grid(row=i // 7, column=i % 7, padx=2, pady=2)
                self.buttons[(base, st)] = b
            self.select(base, self.choice[base])
        f = ttk.Frame(self)
        f.grid(row=2, column=0, pady=6)
        ttk.Button(f, text="Insert", command=self.ok).pack(side="left", padx=4)
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.focus_force()

    def select(self, base, st):
        self.choice[base] = st
        for (b_, s_), btn in self.buttons.items():
            if b_ == base:
                on = s_ == st
                btn.ms_selected = on
                btn.configure(relief="sunken" if on else "raised")
                theme_tk(btn)

    def ok(self):
        pole, head = self.choice["Mpole"], self.choice[self.head]
        self.destroy()
        self.on_pick(pole, head)


class HighLevelPicker(tk.Toplevel):
    """Choose the second head of a high level signal: match the existing head,
    or any primary or secondary head type."""

    def __init__(self, master, states, last, on_pick):
        super().__init__(master)
        self.title("High Level Signal")
        self.transient(master)
        self.on_pick = on_pick
        self.buttons = {}
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        top = ttk.Frame(self, padding=4)
        top.grid(row=0, column=0, sticky="w", padx=6, pady=(6, 0))
        b = tk.Button(top, text="Match existing head", width=24, pady=6,
                      command=lambda: self.select("MATCH"))
        b.bind("<Double-Button-1>", lambda e: (self.select("MATCH"), self.ok()))
        b.pack(side="left")
        ttk.Label(top, text="  or pick a head type below").pack(side="left")
        self.buttons["MATCH"] = b
        for row, (base, title) in enumerate([("Mpri", "Primary head"), ("Msec", "Secondary head")], 1):
            lf = ttk.LabelFrame(self, text=title, padding=4)
            lf.grid(row=row, column=0, sticky="ew", padx=6, pady=4)
            for i, st in enumerate(states[base]["states"]):
                img = load_image(os.path.join(PREVIEWS, "States", "%s-%s.png" % (base, st)), 72)
                bt = tk.Button(lf, text=st, image=img, compound="top", width=100, wraplength=95,
                               command=lambda c=(base, st): self.select(c))
                bt.bind("<Double-Button-1>", lambda e, c=(base, st): (self.select(c), self.ok()))
                bt.grid(row=i // 7, column=i % 7, padx=2, pady=2)
                self.buttons[(base, st)] = bt
        self.select(last if last in self.buttons else "MATCH")
        f = ttk.Frame(self)
        f.grid(row=3, column=0, pady=6)
        ttk.Button(f, text="Insert", command=self.ok).pack(side="left", padx=4)
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.focus_force()

    def select(self, choice):
        self.choice = choice
        for c, btn in self.buttons.items():
            on = c == choice
            btn.ms_selected = on
            btn.configure(relief="sunken" if on else "raised")
            theme_tk(btn)

    def ok(self):
        c = self.choice
        self.destroy()
        self.on_pick(c)


def read_csv_rows(path):
    """The rows of a CSV file Mini Signals' Lisp wrote ([] when it is missing)."""
    try:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            return [r for r in csv.reader(f) if r]
    except OSError:
        return []


def save_csv(parent, title, name, rows, folder=""):
    """Ask where to save rows as a CSV file and write it; the path or None."""
    path = filebox.save_file(parent, title, filebox.CSV, name, folder)
    if not path:
        return None
    try:
        with open(path, "w", newline="", encoding="utf-8-sig") as f:   # with a BOM, so Excel reads it right
            csv.writer(f).writerows(rows)
    except OSError as e:
        messagebox.showwarning(title, "Could not write %s:\n%s\n\nIs it open in another program?" % (path, e),
                               parent=parent)
        return None
    return path


def tick_images(master):
    """The four tick boxes of a list: ticked, not ticked, some of them, and left out for another reason."""
    out, t = {}, THEME
    for k in ("on", "off", "some", "no"):
        im = out[k] = tk.PhotoImage(master=master, width=16, height=16)
        fill = "#3cbe50" if k == "on" else t["field"]
        im.put("#3cbe50" if k == "on" else t["border"] if k == "no" else t["fg_dim"], to=(1, 1, 15, 15))
        im.put(fill, to=(2, 2, 14, 14))
        if k == "on":
            for x, y in ((4, 7), (5, 8), (6, 9), (7, 8), (8, 7), (9, 6), (10, 5), (11, 4)):
                im.put("#ffffff", to=(x, y, x + 1, y + 3))
        elif k == "some":
            im.put("#3cbe50", to=(5, 5, 11, 11))
        elif k == "no":
            im.put(t["fg_dim"], to=(5, 7, 11, 9))
    return out


def tree(parent, cols, widths, height=12, stretch_all=False):
    """A themed list with a scroll bar; returns (frame, treeview). stretch_all: every column
    shares any extra width, not just the last (and very wide) ones."""
    f = ttk.Frame(parent)
    tv = ttk.Treeview(f, columns=cols, show="headings", height=height, selectmode="browse")
    for c, w in zip(cols, widths):
        tv.heading(c, text=c, anchor="w")
        tv.column(c, width=w, minwidth=40, stretch=(stretch_all or w == widths[-1] or w > 200),
                  anchor="w")
    sb = ttk.Scrollbar(f, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    tv.pack(side="left", fill="both", expand=True)
    sb.pack(side="left", fill="y")
    return f, tv


class DrawingCheckWindow(tk.Toplevel):
    """The problems Mini Signals finds on the drawing, listed here only:
    nothing is drawn. Double-click an issue to zoom to it in CADCraft."""

    SEV = {"Error": 0, "Warning": 1, "Info": 2}

    def __init__(self, master):
        super().__init__(master)
        self.app = master
        self.title("Drawing Check")
        self.transient(master)
        self.rows = []
        self.bind("<Escape>", lambda e: self.destroy())
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.summary = ttk.Label(self, text="Checking the drawing...", padding=(8, 6, 8, 2))
        self.summary.grid(row=0, column=0, sticky="w")
        f, self.tv = tree(self, ("Severity", "Area", "Issue"), (80, 80, 560), height=16)
        f.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        t = THEME
        self.tv.tag_configure("Error", foreground="#e05252" if t["bg"] < "#8" else "#c0392b")
        self.tv.tag_configure("Warning", foreground="#e0a030" if t["bg"] < "#8" else "#a35f00")
        self.tv.tag_configure("Info", foreground=t["fg_dim"])
        self.tv.bind("<Double-Button-1>", lambda e: self.zoom())
        self.tv.bind("<Return>", lambda e: self.zoom())
        ttk.Label(self, text="Double-click an issue to zoom to it in CADCraft. Nothing is drawn on the drawing.",
                  style="Hint.TLabel").grid(row=2, column=0, sticky="w", padx=8)
        b = ttk.Frame(self)
        b.grid(row=3, column=0, pady=6)
        ttk.Button(b, text="Zoom to", command=self.zoom).pack(side="left", padx=4)
        ttk.Button(b, text="Check again", command=self.run).pack(side="left", padx=4)
        ttk.Button(b, text="Save as CSV...", command=self.export).pack(side="left", padx=4)
        ttk.Button(b, text="Close", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (master.winfo_rootx() + 60, master.winfo_rooty() + 60))
        theme_tk(self)
        self.run()

    def run(self):
        self.summary.configure(text="Checking the drawing...")
        path = os.path.join(ROOT, "CADCraft", "ms-check.csv")
        runner = self.app.runner

        def job():
            runner.bridge.tool("cancel")
            runner.prepare()
            try:
                os.remove(path)
            except OSError:
                pass
            r = runner.bridge.lisp("(ms-chk-run)")
            if isinstance(r, dict) and r.get("error"):
                raise RuntimeError("Drawing check: " + r["error"])
            rows = read_csv_rows(path)[1:]
            self.after(0, lambda: self.show(rows))
        runner.submit(job, "Drawing check finished")

    def show(self, rows):
        if not self.winfo_exists():
            return
        self.rows = sorted(rows, key=lambda r: self.SEV.get(r[0], 3))
        self.tv.delete(*self.tv.get_children())
        for i, r in enumerate(self.rows):
            self.tv.insert("", "end", iid=str(i), values=r[:3], tags=(r[0],))
        n = {k: sum(1 for r in rows if r[0] == k) for k in self.SEV}
        if not rows:
            self.summary.configure(text="No problems found.")
        else:
            self.summary.configure(text="%d error(s), %d warning(s), %d note(s)." % (n["Error"], n["Warning"], n["Info"]))

    def zoom(self):
        sel = self.tv.selection()
        if not sel:
            return
        r = self.rows[int(sel[0])]
        if len(r) < 5 or not r[3]:
            self.app.set_status("That issue has no single place on the drawing", False)
            return
        x, y = float(r[3]), float(r[4])
        bridge = self.app.runner.bridge

        def job():
            v = bridge.lisp("(ms-scale)")
            sc = float(re.sub(r"[^0-9.eE+-]", "", str(v.get("value") if isinstance(v, dict) else 1)) or 1)
            bridge.tool("execute", command="zoom", params={"mode": "center", "center": [x, y], "height": 25 * sc})
        self.app.runner.submit(job, "Zoomed to the issue")

    def export(self):
        if not self.rows:
            return
        save_csv(self, "Drawing Check", "Drawing Check", [["Severity", "Area", "Issue", "X", "Y"]] + self.rows)


class SimplePdf:
    """A small PDF writer (no extra packages): A4 pages of Helvetica text,
    lines and shaded boxes, enough for a report of tables."""

    W, H = 595.0, 842.0
    # Helvetica character widths (per 1000), for fitting text in columns
    _W = {c: 556 for c in "0123456789"}
    _W.update({" ": 278, ".": 278, ",": 278, ":": 278, ";": 278, "-": 333, "+": 584, "(": 333, ")": 333,
               "/": 278, "%": 889, "=": 584, "i": 222, "l": 222, "j": 222, "f": 278, "t": 278, "r": 333,
               "I": 278, "J": 500, "m": 833, "w": 722, "M": 833, "W": 944, "s": 500, "c": 500, "k": 500,
               "v": 500, "x": 500, "y": 500, "z": 500})

    def __init__(self, title):
        self.title = title
        self.pages = []
        self.ops = None

    @staticmethod
    def clean(s):
        s = str(s).replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'") \
            .replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
        s = s.encode("latin-1", "replace").decode("latin-1")
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def width(self, s, size, bold=False):
        return sum(self._W.get(c, 611 if c.isupper() else 556) for c in str(s)) * size / 1000.0 * (1.05 if bold else 1)

    def fit(self, s, size, w, bold=False):
        s = str(s)
        while s and self.width(s, size, bold) > w:
            s = s[:-1]
        return s

    def new_page(self):
        self.ops = []
        self.pages.append(self.ops)

    def text(self, x, y, s, size=10, bold=False, grey=0.0):
        self.ops.append("BT %.2f g /%s %.1f Tf %.2f %.2f Td (%s) Tj ET" % (
            grey, "F2" if bold else "F1", size, x, y, self.clean(s)))

    def line(self, x1, y1, x2, y2, w=0.5, grey=0.0):
        self.ops.append("%.2f G %.2f w %.2f %.2f m %.2f %.2f l S" % (grey, w, x1, y1, x2, y2))

    def box(self, x, y, w, h, grey=0.9):
        self.ops.append("%.2f g %.2f %.2f %.2f %.2f re f" % (grey, x, y, w, h))

    def save(self, path):
        objs = []
        def add(s):
            objs.append(s)
            return len(objs)
        f1 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        pages_id = len(objs) + 1 + 2 * len(self.pages)
        kids = []
        for ops in self.pages:
            data = "\n".join(ops).encode("latin-1")
            c = add(b"<< /Length %d >>\nstream\n" % len(data) + data + b"\nendstream")
            kids.append(add("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
                            "/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> >>"
                            % (pages_id, self.W, self.H, c, f1, f2)))
        add("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % k for k in kids), len(kids)))
        info = add("<< /Title (%s) /Producer (Mini Signals) >>" % self.clean(self.title))
        cat = add("<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offs = []
        for i, o in enumerate(objs, 1):
            offs.append(len(out))
            out += b"%d 0 obj\n" % i + (o if isinstance(o, bytes) else o.encode("latin-1")) + b"\nendobj\n"
        x = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        for o in offs:
            out += b"%010d 00000 n \n" % o
        out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, cat, info, x)
        with open(path, "wb") as f:
            f.write(out)


class PdfReport:
    """Headings, paragraphs and tables flowed down A4 pages, with a footer."""

    M = 42.0

    def __init__(self, title, sub):
        self.pdf = SimplePdf(title)
        self.title, self.sub = title, sub
        self.y = 0
        self.page()

    def page(self):
        p = self.pdf
        p.new_page()
        n = len(p.pages)
        p.text(self.M, 20, "%s - %s" % (self.title, self.sub), 8, grey=0.4)
        p.text(p.W - self.M - 40, 20, "Page %d" % n, 8, grey=0.4)
        p.line(self.M, 32, p.W - self.M, 32, 0.4, 0.6)
        self.y = p.H - self.M

    def need(self, h):
        if self.y - h < 50:
            self.page()

    def heading(self, s, size=13):
        self.need(size + 30)
        self.y -= size + 6
        self.pdf.text(self.M, self.y, s, size, True)
        self.y -= 6

    def para(self, s, size=9.5, bold=False):
        words, line = str(s).split(), ""
        width = self.pdf.W - 2 * self.M
        for w in words + [None]:
            t = (line + " " + w).strip() if w else None
            if w is None or self.pdf.width(t, size, bold) > width:
                if line:
                    self.need(size + 4)
                    self.y -= size + 3
                    self.pdf.text(self.M, self.y, line, size, bold)
                line = w or ""
            else:
                line = t
        self.y -= 3

    def table(self, heads, rows, widths=None, size=8.5, right=()):
        """right: the columns (0 first) whose text ends at the right-hand edge."""
        p = self.pdf

        def cell(i, v, x, w, bold=False):
            v = p.fit(v, size, w - 6, bold)
            p.text(x + w - 3 - p.width(v, size, bold) if i in right else x + 3, self.y + 2, v, size, bold)
        full = p.W - 2 * self.M
        if not widths:
            widths = [full / len(heads)] * len(heads)
        sc = min(1.0, full / sum(widths))
        widths = [w * sc for w in widths]
        rh = size + 6

        def head():
            self.need(2 * rh)
            self.y -= rh
            p.box(self.M, self.y - 2, sum(widths), rh, 0.85)
            x = self.M
            for i, (h, w) in enumerate(zip(heads, widths)):
                cell(i, h, x, w, True)
                x += w
        head()
        for r in rows:
            if self.y - rh < 50:
                self.page()
                head()
            self.y -= rh
            x = self.M
            for i, (v, w) in enumerate(zip(r, widths)):
                cell(i, v, x, w)
                x += w
            p.line(self.M, self.y - 2, self.M + sum(widths), self.y - 2, 0.3, 0.75)
        self.y -= 8

    def save(self, path):
        self.pdf.save(path)


class TableExportWindow(tk.Toplevel):
    """Every table on the drawing (key, schedules, phase table, cable schedule,
    intergreen matrix), each saved as its own CSV file."""

    def __init__(self, master):
        super().__init__(master)
        self.app = master
        self.title("Export Tables to CSV")
        self.transient(master)
        self.tables, self.folder = [], ""
        self.bind("<Escape>", lambda e: self.destroy())
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.summary = ttk.Label(self, text="Finding the tables...", padding=(8, 6, 8, 2))
        self.summary.grid(row=0, column=0, sticky="w")
        f, self.tv = tree(self, ("Table", "Rows", "Layer", "Tab"), (300, 60, 170, 90), height=8)
        f.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        self.tv.configure(selectmode="extended")
        self.tv.bind("<Double-Button-1>", lambda e: self.export())
        b = ttk.Frame(self)
        b.grid(row=2, column=0, pady=6)
        ttk.Button(b, text="Save selected as CSV...", command=self.export).pack(side="left", padx=4)
        ttk.Button(b, text="Save all to a folder...", command=self.export_all).pack(side="left", padx=4)
        ttk.Button(b, text="Find again", command=self.run).pack(side="left", padx=4)
        ttk.Button(b, text="Close", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (master.winfo_rootx() + 60, master.winfo_rooty() + 60))
        theme_tk(self)
        self.run()

    def run(self):
        bridge = self.app.runner.bridge

        def job():
            bridge.tool("cancel")
            r = bridge.tool("query_entities", type="Table", limit=500)
            v = bridge.lisp('(getvar "dwgprefix")')
            folder = re.sub(r'^"|"$', "", str(v.get("value") or "")) if isinstance(v, dict) else ""
            self.after(0, lambda: self.show(r.get("entities", []) if isinstance(r, dict) else [],
                                            folder.replace("\\\\", "\\")))
        self.app.runner.submit(job, "Found the tables")

    @staticmethod
    def rows_of(e):
        g = e.get("geometry", {})
        cells = g.get("cells", [])
        rows = [[(c.get("text") or "").replace("\\P", " ") for c in r] for r in cells]
        title = ""
        if g.get("title") and rows:
            title = next((t for t in rows[0] if t), "")
            rows = rows[1:]
        while rows and not any(rows[-1]):
            rows.pop()
        return title, rows

    def show(self, ents, folder):
        if not self.winfo_exists():
            return
        self.folder = folder
        self.tables = []
        self.tv.delete(*self.tv.get_children())
        for e in ents:
            title, rows = self.rows_of(e)
            if not rows:
                continue
            title = title or (e.get("layer") or "Table").replace("MS_", "").replace("_", " ")
            self.tables.append((title, rows))
            self.tv.insert("", "end", iid=str(len(self.tables) - 1),
                           values=(title, len(rows), e.get("layer", ""), e.get("layout") or "Model"))
        self.summary.configure(text="%d table(s) on the drawing. Choose one or more and save each as its own CSV file." %
                               len(self.tables) if self.tables else
                               "No tables on the drawing yet: make them with the buttons on the Tables tab.")

    def name(self, title):
        # title case, but a one-letter unit in brackets stays as it is: "Intergreen Matrix (s)"
        t = " ".join(w if len(w.strip("()")) == 1 and w.startswith("(") else w[:1].upper() + w[1:].lower()
                     for w in title.split()) or "Table"
        return re.sub(r"\s+", " ", t)

    def export(self):
        sel = self.tv.selection()
        if not sel:
            messagebox.showinfo("Export Tables", "Choose a table in the list first.", parent=self)
            return
        done = []
        for i in sel:
            title, rows = self.tables[int(i)]
            p = save_csv(self, "Export %s" % self.name(title), self.name(title), rows, self.folder)
            if p:
                done.append(p)
                self.folder = os.path.dirname(p)
        if done:
            self.app.set_status("Saved " + ", ".join(os.path.basename(p) for p in done), False)

    def export_all(self):
        if not self.tables:
            return
        d = filebox.choose_folder(self, "Folder for the CSV files", self.folder)
        if not d:
            return
        used, done = set(), []
        for title, rows in self.tables:
            n = re.sub(r'[\\\\/:*?"<>|]', "-", self.name(title))
            k, m = 2, n
            while m.lower() in used:
                m, k = "%s %d" % (n, k), k + 1
            used.add(m.lower())
            p = os.path.join(d, m + ".csv")
            try:
                with open(p, "w", newline="", encoding="utf-8-sig") as f:
                    csv.writer(f).writerows(rows)
                done.append(m + ".csv")
            except OSError as e:
                messagebox.showwarning("Export Tables", "Could not write %s:\n%s" % (p, e), parent=self)
        if done:
            messagebox.showinfo("Export Tables", "Saved in %s:\n\n%s" % (d, "\n".join(done)), parent=self)


class AutoLoopsPicker(tk.Toplevel):
    """A group of detector loops in every lane, measured along the kerb from the
    stop line, so they follow a curved kerb. The distances start as those in
    Settings and can be changed for the group being drawn."""

    SETS = [("SystemD", "System D"), ("SA", "SA, speed assessment"), ("SDE2", "Double SDE, 35-45 mph"),
            ("SDE3", "Triple SDE, over 45 mph"), ("MOVA", "MOVA"), ("Custom", "Custom")]
    SHAPES = [("Rectangular", "Rectangular"), ("MOVA", "MOVA diamond"), ("Butterfly", "Butterfly"),
              ("ChevronN", "Chevron, nearside"), ("ChevronO", "Chevron, offside")]

    def __init__(self, master, last, on_pick):
        super().__init__(master)
        self.title("Automatic Loops")
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        last = dict(last or {})
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        f = ttk.Frame(self, padding=8)
        f.grid(row=0, column=0, sticky="nsew")
        names = dict(self.SETS)
        self.set = tk.StringVar(value=names.get({"SDE": "SA"}.get(last.get("set"), last.get("set")), "System D"))
        self.shape = tk.StringVar(value=dict(self.SHAPES).get(last.get("shape"), "Rectangular"))
        self.dist = tk.StringVar(value=last.get("dist") or self.settings_dist())
        self.lanes = tk.IntVar(value=int(last.get("lanes", 1) or 1))
        self.width = tk.StringVar(value=last.get("width") or get_setting("LoopLaneWidth", "3.0"))
        self.labels = tk.BooleanVar(value=last.get("labels", "Yes") != "No")
        self.prefix = tk.StringVar(value=last.get("prefix", ""))
        r = 0
        for text, w in (("Loops", ttk.Combobox(f, textvariable=self.set, values=[n for _k, n in self.SETS],
                                               state="readonly", width=24)),
                        ("Distances (m)", ttk.Entry(f, textvariable=self.dist, width=34)),
                        ("Shape", ttk.Combobox(f, textvariable=self.shape, values=[n for _k, n in self.SHAPES],
                                               state="readonly", width=24)),
                        ("Lanes", ttk.Spinbox(f, from_=1, to=6, textvariable=self.lanes, width=5, state="readonly")),
                        ("Lane width (m)", ttk.Entry(f, textvariable=self.width, width=8)),
                        ("Label prefix", ttk.Entry(f, textvariable=self.prefix, width=8))):
            ttk.Label(f, text=text).grid(row=r, column=0, sticky="w", pady=2)
            w.grid(row=r, column=1, sticky="w", padx=6, pady=2)
            r += 1
        ttk.Checkbutton(f, text="Label each loop with its name and distance", variable=self.labels).grid(
            row=r, column=0, columnspan=2, sticky="w", pady=2)
        self.set.trace_add("write", lambda *a: self.set_changed())
        ttk.Label(f, text="Distances: a name and the metres from the stop line for each loop, such as\n"
                          "IN 100, X 40. They start as those on the Loops page of Settings; a change here\n"
                          "is for this group only. Check them against the scheme's detection design.\n\n"
                          "Then select the kerb line of the approach (it can be curved), pick the stop line\n"
                          "at the kerb and a point upstream in the lanes. Lane 1 is beside the kerb.",
                  style="Hint.TLabel").grid(row=r + 1, column=0, columnspan=2, sticky="w", pady=4)
        b = ttk.Frame(self)
        b.grid(row=1, column=0, pady=6)
        ttk.Button(b, text="Draw", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Distances from Settings", command=lambda: self.dist.set(self.settings_dist())).pack(
            side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.focus_force()

    def key(self, pairs, name):
        return next(k for k, n in pairs if n == name)

    def settings_dist(self):
        k = "Loops" + self.key(self.SETS, self.set.get())
        return get_setting(k, SETTINGS_DEFAULTS[k]) or SETTINGS_DEFAULTS[k]

    def set_changed(self):
        self.dist.set(self.settings_dist())
        mova = dict(self.SHAPES)["MOVA"]           # MOVA loops are diamonds, the others are not
        if self.key(self.SETS, self.set.get()) == "MOVA":
            self.shape.set(mova)
        elif self.shape.get() == mova:
            self.shape.set("Rectangular")

    @staticmethod
    def parse(text):
        """[(name, metres)] from "IN 100, X 40", or None when it can't be read."""
        out = []
        for part in re.split(r"[,;]", text):
            if part.strip():
                m = re.fullmatch(r"\s*(?:([A-Za-z][A-Za-z0-9]*)\s+)?(\d+(?:\.\d+)?)\s*m?\s*", part)
                if not m:
                    return None
                out.append((m.group(1) or "", m.group(2)))
        return out or None

    def ok(self):
        try:
            w = float(self.width.get())
            if w <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Automatic Loops", "Type a lane width in metres, more than 0.", parent=self)
            return
        loops = self.parse(self.dist.get())
        if not loops:
            messagebox.showwarning("Automatic Loops", "Type a name and a distance in metres for each loop, with commas "
                                   "between them, such as IN 100, X 40.", parent=self)
            return
        p = re.sub(r"[^A-Za-z0-9]", "", self.prefix.get())
        r = {"set": self.key(self.SETS, self.set.get()),
             "dist": ", ".join(("%s %s" % d).strip() for d in loops), "shape": self.key(self.SHAPES, self.shape.get()),
             "lanes": str(self.lanes.get()), "width": "%g" % w,
             "labels": "Yes" if self.labels.get() else "No", "prefix": p}
        self.destroy()
        self.on_pick(r)


class LoopTablePicker(tk.Toplevel):
    """The standard details to put under the loop table, chosen by their pictures,
    and the distances for the loops that the old table has no figures for."""

    DETAILS = [("mova", "Loop - MOVA", "MOVA loop"), ("stopline", "Loop - Stop Line", "Stop line loop")]

    def __init__(self, master, last, on_pick):
        super().__init__(master)
        self.title("Loop Table")
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        last = dict(last or {})
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        lf = ttk.LabelFrame(self, text="Standard details under the table: click a picture to include it or leave it out",
                            padding=6)
        lf.grid(row=0, column=0, padx=8, pady=6)
        self.on, self.tiles = {}, {}
        for i, (key, name, _text) in enumerate(self.DETAILS):
            self.on[key] = last.get(key, "Yes") != "No"
            img = load_image(os.path.join(PREVIEWS, "Standards", name + ".png"), 230)
            b = tk.Button(lf, image=img, compound="top", width=250, command=lambda k=key: self.toggle(k))
            b.image = img
            b.grid(row=0, column=i, padx=4, pady=2, sticky="nsew")
            self.tiles[key] = b
        f = ttk.Frame(self, padding=(8, 2))
        f.grid(row=1, column=0, sticky="w")
        self.keep = tk.BooleanVar(value=last.get("keep", "Yes") != "No")
        ttk.Checkbutton(f, text="Keep the A, B, width and notes typed in the old table, if there is one",
                        variable=self.keep).grid(row=0, column=0, columnspan=4, sticky="w", pady=2)
        self.a, self.b = tk.StringVar(value=last.get("a", "0.3")), tk.StringVar(value=last.get("b", "0.5"))
        for c, (text, v) in enumerate((("Near side A (m)", self.a), ("Off side B (m)", self.b))):
            ttk.Label(f, text=text).grid(row=1, column=2 * c, sticky="w", padx=(0 if c == 0 else 14, 4), pady=2)
            ttk.Entry(f, textvariable=v, width=8).grid(row=1, column=2 * c + 1, sticky="w")
        ttk.Label(f, text="For loops with no figures to keep. Empty for a blank column.", style="Hint.TLabel").grid(
            row=2, column=0, columnspan=4, sticky="w", pady=2)
        b = ttk.Frame(self)
        b.grid(row=2, column=0, pady=6)
        ttk.Button(b, text="Place Table", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.show()
        self.focus_force()

    def toggle(self, key):
        self.on[key] = not self.on[key]
        self.show()

    def show(self):
        for key, _name, text in self.DETAILS:
            b, on = self.tiles[key], self.on[key]
            b.ms_selected = on
            b.configure(relief="sunken" if on else "raised", text=text + (": included" if on else ": left out"))
            theme_tk(b)

    def ok(self):
        r = {k: "Yes" if v else "No" for k, v in self.on.items()}
        r.update(keep="Yes" if self.keep.get() else "No", a=self.a.get().strip(), b=self.b.get().strip())
        self.destroy()
        self.on_pick(r)


class StreetWorksPicker(tk.Toplevel):
    """The layouts of Safety at Street Works and Road Works (2013), drawn along a
    kerb, sized from its Setting out site table (inside the back cover): pick the
    layout, the road and the column for the width of the works."""

    LAYOUTS = [("Basic", "Basic layout with a works vehicle", "page 21"),
               ("GiveTake", "Traffic control by give and take", "page 57, 30 mph or less"),
               ("Priority", "Traffic control by priority signs", "page 59"),
               ("Signals", "Traffic control by portable traffic signals", "page 65"),
               ("StopGo", "Traffic control by Stop/Go boards", "page 61")]
    # as *ms-sw-roads* in MiniSignals.lsp: name, visibility, D from-to, taper
    # lengths, cones and lights for works 1 to 7 m wide, S, E from-to, signs, speeds
    ROADS = [("S30", "Single carriageway, 30 mph or less", 60, (20, 45), (13, 26, 39, 52, 65, 78, 91),
              (4, 4, 6, 7, 9, 10, 12), (0, 0, 0, 0, 0, 0, 0), 0.5, (10, 30), 600, (30, 20)),
             ("S40", "Single carriageway, 40 mph", 60, (45, 110), (20, 40, 60, 80, 100, 120, 140),
              (4, 6, 8, 10, 13, 15, 17), (3, 5, 7, 9, 12, 14, 16), 0.5, (30, 45), 750, (40,)),
             ("S50", "Single carriageway, 50 mph or more", 75, (275, 450), (25, 50, 75, 100, 125, 150, 175),
              (4, 7, 10, 13, 15, 18, 21), (3, 6, 9, 12, 14, 17, 20), 1.2, (30, 45), 750, (50, 60)),
             ("D40", "All-purpose dual carriageway, 40 mph or less", 60, (110, 275),
              (25, 50, 75, 100, 125, 150, 175), (4, 7, 10, 13, 15, 18, 21), (3, 6, 9, 12, 14, 17, 20), 0.5,
              (30, 45), 750, (40, 30, 20))]
    LAMPS = [("Table", "As the table (and along the works at 40 mph and over)"), ("All", "On every cone"),
             ("None", "None")]
    TITLE = "Safety at Street Works"
    PAGE_FROM = "The book's "
    WIDTH_LABEL = "Works area width from the kerb (m)"
    HINT = ("Then select the kerb beside the works (or press Enter and draw it), pick the two ends\n"
            "of the works along it and a point on the opposite kerb. The kerb can be curved; signs\n"
            "beyond its ends follow its end directions. Uses the Traffic Management, Temporary\n"
            "Signs and Signals blocks, sized by Settings. An information board is not drawn.")

    @staticmethod
    def lclear(v):
        return 0.5 if v <= 30 else 15.0 if v <= 40 else 30.0 if v <= 50 else 60.0

    @staticmethod
    def cclear(v):
        return 2.0 if v <= 30 else 5.0

    def __init__(self, master, last, on_pick):
        super().__init__(master)
        self.title(self.TITLE)
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        last = dict(last or {})
        if last.get("layout") not in [k for k, _n, _p in self.LAYOUTS]:
            last.pop("layout", None)
        if last.get("road") not in [r[0] for r in self.ROADS]:
            last.pop("road", None)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        self.layout = tk.StringVar(value=last.get("layout", self.LAYOUTS[0][0]))
        self.road = tk.StringVar(value=last.get("road", self.ROADS[0][0]))
        self.speed = tk.StringVar(value=last.get("speed", ""))
        self.works = tk.StringVar(value=last.get("works", "2.5"))
        self.col = tk.IntVar(value=int(last.get("col", 3) or 3))
        self.col_set = last.get("colset") == "Yes"
        self.D = tk.StringVar(value=last.get("D", ""))
        self.E = tk.StringVar(value=last.get("E", ""))
        self.vehicle = tk.BooleanVar(value=last.get("vehicle", "Yes") != "No")
        self.lamps = tk.StringVar(value=dict(self.LAMPS).get(last.get("lamps", "Table"), self.LAMPS[0][1]))
        self.note = tk.BooleanVar(value=last.get("note", "Yes") != "No")
        self.sign_pct_on = tk.BooleanVar(value=float(last.get("signpct", 0) or 0) > 0)
        self.sign_pct = tk.StringVar(value=last.get("signpct") if float(last.get("signpct", 0) or 0) > 0 else "100")
        lf = ttk.LabelFrame(self, text="Layout: click a picture", padding=4)
        lf.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        self.tiles = {}
        for i, (k, name, page) in enumerate(self.LAYOUTS):
            f = tk.Frame(lf, highlightthickness=3, cursor="hand2")
            nc = 3 if len(self.LAYOUTS) > 4 else 2
            f.grid(row=i // nc, column=i % nc, padx=3, pady=2, sticky="n")
            c = tk.Canvas(f, width=270, height=104, highlightthickness=0, cursor="hand2")
            c.pack(padx=2, pady=2)
            lb = tk.Label(f, text=name, font=("TkDefaultFont", 9, "bold"))
            lb.pack()
            hl = tk.Label(f, text=self.PAGE_FROM + page, font=("TkDefaultFont", 8))
            hl.pack(pady=(0, 2))
            for w in (f, c, lb, hl):
                w.bind("<Button-1>", lambda e, k=k: self.pick_layout(k))
                w.bind("<Double-Button-1>", lambda e, k=k: (self.pick_layout(k), self.ok()))
            self.tiles[k] = (f, c)
        self.veh_box = ttk.Checkbutton(lf, text="With the works vehicle in front of the works (clearance C)",
                                       variable=self.vehicle, command=self.show_tiles)
        nc = 3 if len(self.LAYOUTS) > 4 else 2
        self.veh_box.grid(row=(len(self.LAYOUTS) + nc - 1) // nc, column=0, columnspan=nc, sticky="w", padx=4,
                          pady=(2, 0))
        rf = ttk.LabelFrame(self, text="Road", padding=6)
        rf.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        names = {r[0]: r[1] for r in self.ROADS}
        self.road_name = tk.StringVar(value=names.get(self.road.get(), self.ROADS[0][1]))
        rc = ttk.Combobox(rf, textvariable=self.road_name, values=[r[1] for r in self.ROADS], state="readonly",
                          width=44)
        rc.grid(row=0, column=0, columnspan=4, sticky="w")
        rc.bind("<<ComboboxSelected>>", lambda e: (self.road.set(next(r[0] for r in self.ROADS
                                                                       if r[1] == self.road_name.get())),
                                                  self.road_changed()))
        ttk.Label(rf, text="Speed limit (mph)").grid(row=4, column=0, sticky="w", pady=(6, 0))
        self.speed_box = ttk.Combobox(rf, textvariable=self.speed, width=5, state="readonly")
        self.speed_box.grid(row=4, column=1, sticky="w", padx=6, pady=(6, 0))
        self.speed_box.bind("<<ComboboxSelected>>", lambda e: self.changed())
        ttk.Label(rf, text=self.WIDTH_LABEL).grid(row=5, column=0, sticky="w", pady=(4, 0))
        e = ttk.Entry(rf, textvariable=self.works, width=6)
        e.grid(row=5, column=1, sticky="w", padx=6, pady=(4, 0))
        self.works.trace_add("write", lambda *a: self.width_changed())
        tf = ttk.LabelFrame(self, text="Setting out site (the table inside the back cover): click the width column",
                            padding=6)
        tf.grid(row=2, column=0, sticky="ew", padx=8, pady=4)
        self.tf = tf
        ttk.Label(tf, text="Width of works including\nsideways safety zone", justify="left").grid(
            row=0, column=0, sticky="w")
        self.col_btns, self.cells = [], {}
        for c in range(7):
            b = ttk.Radiobutton(tf, text="%d m" % (c + 1), value=c + 1, variable=self.col, style="Toolbutton",
                                command=self.col_clicked, width=5)
            b.grid(row=0, column=c + 1, padx=1, sticky="ew")
            self.col_btns.append(b)
        for r, name in enumerate(("T  taper length (m)", "No of cones", "No of lights"), 1):
            ttk.Label(tf, text=name).grid(row=r, column=0, sticky="w")
            for c in range(7):
                l = ttk.Label(tf, text="", anchor="center", width=5)
                l.grid(row=r, column=c + 1)
                self.cells[(r, c)] = l
        self.facts = ttk.Label(tf, text="", justify="left")
        self.facts.grid(row=4, column=0, columnspan=8, sticky="w", pady=(6, 0))
        df = ttk.Frame(tf)
        df.grid(row=5, column=0, columnspan=8, sticky="w", pady=(6, 0))
        ttk.Label(df, text="D, first sign to the lead-in taper (m)").grid(row=0, column=0, sticky="w")
        self.D_box = ttk.Spinbox(df, textvariable=self.D, width=6, increment=5)
        self.D_box.grid(row=0, column=1, padx=6)
        self.D_range = ttk.Label(df, style="Hint.TLabel")
        self.D_range.grid(row=0, column=2, sticky="w")
        ttk.Label(df, text="E, last cone to the End sign (m)").grid(row=1, column=0, sticky="w")
        self.E_box = ttk.Spinbox(df, textvariable=self.E, width=6, increment=5)
        self.E_box.grid(row=1, column=1, padx=6)
        self.E_range = ttk.Label(df, style="Hint.TLabel")
        self.E_range.grid(row=1, column=2, sticky="w")
        of = ttk.LabelFrame(self, text="Drawing", padding=6)
        of.grid(row=3, column=0, sticky="ew", padx=8, pady=4)
        ttk.Label(of, text="Warning lamps").grid(row=0, column=0, sticky="w")
        ttk.Combobox(of, textvariable=self.lamps, values=[n for _k, n in self.LAMPS], state="readonly",
                     width=48).grid(row=0, column=1, sticky="w", padx=6)
        sf = ttk.Frame(of)
        sf.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Checkbutton(sf, text="Draw the signs at", variable=self.sign_pct_on,
                        command=self.pct_changed).pack(side="left")
        self.pct_box = ttk.Spinbox(sf, from_=10, to=1000, increment=25, width=6, textvariable=self.sign_pct)
        self.pct_box.pack(side="left", padx=4)
        ttk.Label(sf, text="% of their normal size, not the Settings sizes").pack(side="left")
        ttk.Label(of, text="Settings now: Traffic Management %s%%, Temporary Signs %s%%, Signs General %s%% "
                           "(Signals Ahead). Cones, barriers and signals keep their size." % (
                               get_setting("TMSignsScale", "100") or "100", get_setting("TempSignsScale", "100") or "100",
                               get_setting("SignsScale", "100") or "100"),
                  style="Hint.TLabel").grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(of, text="Add a note of the sizes used (pick where it goes, Enter for none)",
                        variable=self.note).grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(self, text=self.HINT, style="Hint.TLabel", justify="left").grid(row=4, column=0, padx=10, pady=4, sticky="w")
        b = ttk.Frame(self)
        b.grid(row=5, column=0, pady=6)
        ttk.Button(b, text="Draw", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.road_changed(first=True)
        self.pct_changed()
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, max(0, master.winfo_pointery() - 200)))
        theme_tk(self)
        self.show_tiles()
        self.focus_force()

    def pct_changed(self):
        self.pct_box.state(["!disabled"] if self.sign_pct_on.get() else ["disabled"])

    def pick_layout(self, k):
        self.layout.set(k)
        self.changed()
        self.show_tiles()

    def show_tiles(self):
        for k, (f, c) in self.tiles.items():
            col = THEME["accent"] if k == self.layout.get() else THEME["bg"]
            f.configure(highlightbackground=col, highlightcolor=col)
            self.paint(c, k)

    def paint(self, c, kind):
        """A small plan of the layout, as the book draws it: the works in the top lane, the
        traffic beside them going right, the opposing traffic's signs below the road."""
        c.delete("all")
        W, y0, y1 = 270, 34, 70                      # the carriageway
        c.create_rectangle(0, y0, W, y1, fill="#b4b4b4", outline="")
        c.create_line(0, y0, W, y0, fill="#505050")
        c.create_line(0, y1, W, y1, fill="#505050")
        for x in range(4, W, 16):
            c.create_line(x, 52, x + 8, 52, fill="white", width=2)
        basic = kind == "Basic"
        a, b = (112, 196) if basic else (118, 172)   # the works area
        ts, te, xe = (52, 104, 206) if basic else (104, 114, 182)
        cy = 47                                      # the cone line
        c.create_rectangle(a, y0 + 1, b, cy - 3, fill="#96c896", outline="#d01010", width=2)
        if basic and self.vehicle.get():
            c.create_polygon(a + 4, y0 + 4, a + 3, (y0 + cy) / 2 - 1, a + 4, cy - 6, a + 24, cy - 6,
                             a + 25, (y0 + cy) / 2 - 1, a + 24, y0 + 4, fill="#ffec00", outline="#404040",
                             smooth=False)            # the van, front to the traffic
            c.create_polygon(a + 7, y0 + 5, a + 6, (y0 + cy) / 2 - 1, a + 7, cy - 7, a + 10, cy - 7, a + 10,
                             y0 + 5, fill="#c4ced4", outline="#404040")
            c.create_rectangle(a + 18, y0 + 5, a + 19, cy - 7, fill="#f59628", outline="")
        if basic:
            c.create_rectangle(a + 30, y0 + 4, b - 4, cy - 6, outline="#d01010")
        for k_ in range(6):                          # cones
            t = k_ / 5.0
            x, y = ts + t * (te - ts), y0 + t * (cy - y0)
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#e02020", outline="")
        for x in range(int(te), int(b), 12):
            c.create_oval(x - 2, cy - 2, x + 2, cy + 2, fill="#e02020", outline="")
        for k_ in range(4):
            t = k_ / 3.0
            x, y = b + 2 + t * (xe - b - 2), cy + t * (y0 - cy)
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#e02020", outline="")
        c.create_line(a - 3, y0, a - 3, cy, fill="#d01010", width=3, dash=(3, 2))   # barriers, 0.5 m off
        if not basic:
            c.create_line(b + 3, y0, b + 3, cy, fill="#d01010", width=3, dash=(3, 2))

        def tri(x, y, up=True):
            d = -1 if up else 1
            c.create_polygon(x, y + 7 * d, x - 7, y - 5 * d, x + 7, y - 5 * d, fill="white", outline="#e01010",
                             width=2)

        def disc(x, y, col, outline=None):
            c.create_oval(x - 6, y - 6, x + 6, y + 6, fill=col, outline=outline or col, width=2)

        def square(x, y, col):
            c.create_rectangle(x - 6, y - 6, x + 6, y + 6, fill=col, outline="white")

        def signal(x, y, d):
            c.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#202020")
            c.create_line(x, y, x + 12 * d, y, fill="#d01010", arrow="last", width=2)
        top, bot = 18, 86                            # the near and far signs
        if kind == "Basic":
            near = [(10, tri), (32, tri)]
            far = [(260, tri), (238, tri)]
            tri(232, top); tri(36, bot, False)
        elif kind == "GiveTake":
            near, far = [(30, tri), (66, tri)], [(250, tri), (214, tri)]
        elif kind == "Priority":
            near, far = [(16, tri), (44, tri)], [(256, tri), (228, tri)]
            disc(76, top, "white", "#e01010")
            square(204, bot, "#1060d0")
        elif kind == "StopGo":
            near, far = [(16, tri), (44, tri)], [(256, tri), (228, tri)]
            square(80, top, "#e01010")
            square(200, bot, "#e01010")
            for x, y in ((ts - 8, top), (xe + 8, bot)):          # the Stop/Go boards
                c.create_arc(x - 7, y - 7, x + 7, y + 7, start=90, extent=180, fill="#e01010", outline="#e01010")
                c.create_arc(x - 7, y - 7, x + 7, y + 7, start=270, extent=180, fill="#109040", outline="#109040")
        else:
            near, far = [(12, tri), (34, tri), (56, tri)], [(258, tri), (236, tri), (214, tri)]
            square(86, top, "#e01010")
            square(194, bot, "#e01010")
            signal(a + 2, cy + 6, -1)
            signal(b - 2, y1 + 6, 1)
        for x, f in near:
            f(x, top)
        for x, f in far:
            f(x, bot, False)
        c.create_line(150, 62, 176, 62, fill="white", width=2, arrow="last")

    def row(self):
        return next(r for r in self.ROADS if r[0] == self.road.get())

    def road_changed(self, first=False):
        r = self.row()
        speeds = [str(v) for v in sorted(r[10])]
        self.speed_box.configure(values=speeds)
        if self.speed.get() not in speeds:
            self.speed.set(str(r[10][0]))
        (d0, d1), (e0, e1) = r[3], r[8]
        self.D_box.configure(from_=d0, to=d1)
        self.E_box.configure(from_=e0, to=e1)
        self.D_range.configure(text="the table gives %d to %d" % (d0, d1))
        self.E_range.configure(text="the table gives %d to %d" % (e0, e1))
        def inside(v, lo, hi):
            try:
                return lo <= float(v) <= hi
            except ValueError:
                return False
        if not first or not inside(self.D.get(), d0, d1):
            self.D.set(str(d1))
        if not first or not inside(self.E.get(), e0, e1):
            self.E.set(str(e1))
        self.width_changed(keep=first and self.col_set)

    def works_width(self):
        try:
            v = float(self.works.get())
            return v if v > 0 else None
        except ValueError:
            return None

    def width_changed(self, keep=False):
        ww = self.works_width()
        if ww is not None and not keep:
            self.col.set(min(7, max(1, math.ceil(ww + self.row()[7] - 1e-9))))
            self.col_set = False
        self.changed()

    def col_clicked(self):
        self.col_set = True
        self.changed()

    def changed(self):
        r = self.row()
        lay = self.layout.get()
        for c in range(7):
            on = c + 1 == self.col.get()
            for k, vals in ((1, r[4]), (2, r[5]), (3, r[6])):
                v = vals[c]
                self.cells[(k, c)].configure(text=str(v) if v else "-",
                                             font=("TkDefaultFont", 9, "bold") if on else ("TkDefaultFont", 9))
        try:
            sp = int(self.speed.get())
        except ValueError:
            sp = r[10][0]
        ww = self.works_width()
        w = (ww or 0) + r[7]
        two = lay != "Basic"
        self.facts.configure(text=(
            "Visibility to the first sign %d m.  S, sideways safety zone %g m.  L, longways clearance %g m.\n"
            "C, clearance to the works vehicle %g m.  Signs %d mm at least.  Coned width %s m%s." % (
                r[2], r[7], self.lclear(sp), self.cclear(sp), r[9], ("%g" % w) if ww else "?",
                ": both tapers at 45 degrees (two-way control), cones 1.2 m apart" if two else
                "; the exit taper at 45 degrees")))
        if ww and w > 7 and not two:
            self.facts.configure(text=self.facts.cget("text") + "\nThe works are wider than the table's 7 m: "
                                 "the 7 m column is used.")
        self.veh_box.state(["!disabled"] if lay == "Basic" else ["disabled"])
        if hasattr(self, "tiles"):
            self.show_tiles()

    def ok(self):
        r = self.row()
        lay = self.layout.get()
        ww = self.works_width()
        if ww is None:
            messagebox.showwarning("Safety at Street Works", "Type the width of the works area from the kerb, "
                                   "in metres.", parent=self)
            return
        try:
            d, e = float(self.D.get()), float(self.E.get())
            if d <= 0 or e < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Safety at Street Works", "Type the distances D and E in metres.", parent=self)
            return
        sp = int(self.speed.get())
        if lay in ("GiveTake", "Priority", "Signals", "StopGo") and r[0] == "D40":
            messagebox.showwarning("Safety at Street Works", "Give and take, priority signs, portable signals and "
                                   "Stop/Go boards are for single carriageway roads.", parent=self)
            return
        if lay == "GiveTake" and sp > 30:
            messagebox.showwarning("Safety at Street Works", "Give and take is only for roads with a speed limit "
                                   "of 30 mph or less.", parent=self)
            return
        c = self.col.get()
        res = {"layout": lay, "road": r[0], "speed": str(sp), "works": "%g" % ww, "col": str(c),
               "colset": "Yes" if self.col_set else "No",
               "T": str(r[4][c - 1]), "N": str(r[5][c - 1]), "lights": str(r[6][c - 1]), "S": "%g" % r[7],
               "L": "%g" % self.lclear(sp), "C": "%g" % self.cclear(sp), "size": str(r[9]),
               "D": "%g" % d, "E": "%g" % e, "vehicle": "Yes" if self.vehicle.get() else "No",
               "lamps": next(k for k, n in self.LAMPS if n == self.lamps.get()),
               "note": "Yes" if self.note.get() else "No", "signpct": "0"}
        if self.sign_pct_on.get():
            try:
                pct = float(self.sign_pct.get())
                if not 1 <= pct <= 2000:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Safety at Street Works", "Type the sign size as a percentage, such as "
                                       "150 for half as big again.", parent=self)
                return
            res["signpct"] = "%g" % pct
        self.destroy()
        self.on_pick(res)


class DualWorksPicker(StreetWorksPicker):
    """The dual carriageway layouts of Safety at Street Works (pages 41 and 42): a lane
    closure on an all-purpose dual carriageway of 40 mph or less, sized from the table's
    dual carriageway row."""

    LAYOUTS = [("Right", "Works in the right lane", "page 41"),
               ("Left", "Works in the left lane, with a guide island", "page 42")]
    ROADS = [r for r in StreetWorksPicker.ROADS if r[0] == "D40"]
    TITLE = "Safety at Street Works: dual carriageway"
    WIDTH_LABEL = "Works area width from its kerb (m)"
    HINT = ("Then select the nearside kerb, on the traffic's left (or press Enter and draw it), pick\n"
            "the two ends of the works along it and a point on the central reserve kerb. The\n"
            "carriageway is taken as two lanes, the lane line half way across. The signs go on the\n"
            "verge and the central reserve. An information board is not drawn.")

    def __init__(self, master, last, on_pick):
        last = dict(last or {})
        last["vehicle"] = "No"
        super().__init__(master, last, on_pick)
        self.veh_box.grid_remove()

    def paint(self, c, kind):
        """A small plan: the carriageway with the works, the central reserve below it
        and the other carriageway, traffic going right; signs on the verge and reserve."""
        c.delete("all")
        W, y0, y1 = 270, 24, 60                      # the carriageway, lane line at ym
        ym = (y0 + y1) / 2
        c.create_rectangle(0, y0, W, y1, fill="#b4b4b4", outline="")
        c.create_rectangle(0, y1, W, y1 + 6, fill="#b4d88c", outline="")   # the central reserve
        c.create_rectangle(0, y1 + 6, W, 100, fill="#b4b4b4", outline="")
        for x in range(4, W, 16):
            c.create_line(x, ym, x + 8, ym, fill="white", width=2)
            c.create_line(x, 84, x + 8, 84, fill="white", width=2)
        c.create_line(150, 44, 176, 44, fill="white", width=2, arrow="last")
        c.create_line(176, 93, 150, 93, fill="white", width=2, arrow="last")

        def cone(x, y):
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#e02020", outline="")

        def run(x0, ya, x1, yb, n):
            for k_ in range(n + 1):
                t = k_ / float(n)
                cone(x0 + t * (x1 - x0), ya + t * (yb - ya))

        def tri(x, y):
            c.create_polygon(x + 7, y, x - 5, y - 7, x - 5, y + 7, fill="white", outline="#e01010", width=2)

        def lane(x, y):
            c.create_rectangle(x - 6, y - 6, x + 6, y + 6, fill="#ffd200", outline="#404040")

        for y in (14, 74):                           # verge and central reserve signs
            tri(10, y); lane(40, y); lane(68, y); tri(258, y)
        if kind == "Right":
            a, b = 160, 214
            c.create_rectangle(a, ym + 4, b, y1 - 1, fill="#96c896", outline="#d01010", width=2)
            run(104, y1, 150, ym + 2, 5); run(150, ym + 2, b, ym + 2, 6); run(b, ym + 2, b + 12, y1, 3)
            c.create_line(a - 4, ym + 3, a - 4, y1, fill="#d01010", width=3, dash=(3, 2))
        else:
            a, b = 196, 240
            run(92, y1, 120, ym + 2, 4); run(120, ym + 2, 160, ym + 2, 4); run(160, ym + 2, 188, y1, 4)
            c.create_line(124, ym + 3, 124, y1, fill="#d01010", width=3, dash=(3, 2))
            c.create_rectangle(a, y0 + 1, b, ym - 4, fill="#96c896", outline="#d01010", width=2)
            run(160, y0, 186, ym - 2, 4); run(186, ym - 2, b, ym - 2, 5); run(b, ym - 2, b + 12, y0, 3)
            c.create_line(a - 4, y0, a - 4, ym - 3, fill="#d01010", width=3, dash=(3, 2))

    def changed(self):
        super().changed()
        r = self.row()
        try:
            sp = int(self.speed.get())
        except ValueError:
            sp = r[10][0]
        ww = self.works_width()
        w = (ww or 0) + r[7]
        self.facts.configure(text=(
            "Visibility to the first sign %d m.  S, sideways safety zone %g m.  L, longways clearance %g m.\n"
            "Signs %d mm at least, with distance plates.  Coned width %s m; the exit taper at 45 degrees.%s" % (
                r[2], r[7], self.lclear(sp), r[9], ("%g" % w) if ww else "?",
                "\nThe guide island is 100 m long, with a taper T at each end." if self.layout.get() == "Left"
                else "")))


class ShuttleWorksPicker(StreetWorksPicker):
    """2-way shuttle works with portable signals and a pedestrian crossing, from the ARTSM
    Guidance on the Use of Portable Signals (section 14, page 33), sized from the Safety at
    Street Works table like the other layouts."""

    LAYOUTS = [("Start", "Crossing at the start of the works", "page 33, as drawn"),
               ("End", "Crossing at the end of the works", "page 33, at the other end")]
    ROADS = [r for r in StreetWorksPicker.ROADS if r[0] != "D40"]
    TITLE = "Street Works: shuttle works with a pedestrian crossing"
    CROSSING = True
    PAGE_FROM = "ARTSM guidance "
    HINT = ("Then select the kerb beside the works (or press Enter and draw it), pick the two ends\n"
            "of the works along it and a point on the opposite kerb. Two portable signals for each\n"
            "approach, a pedestrian signal and push button at each end of the crossing, barriers\n"
            "either side of it. ARTSM: the crossing within 15 m of the primary signal, 30 mph roads.")

    def __init__(self, master, last, on_pick):
        last = dict(last or {})
        last["vehicle"] = "No"
        self.W = tk.StringVar(value=last.get("W", "3.5"))
        self.wait = tk.StringVar(value=last.get("wait", "3"))
        self.advance = tk.BooleanVar(value=last.get("advance", "Yes") != "No")
        self.picked = on_pick
        super().__init__(master, last, self.add_extra)
        lf = self.veh_box.master
        self.veh_box.grid_remove()
        xf = ttk.Frame(lf)
        xf.grid(row=10, column=0, columnspan=2, sticky="w", padx=4, pady=(4, 0))
        self.clear = tk.BooleanVar(value=last.get("clear", "Yes") != "No")
        if self.CROSSING:
            ttk.Label(xf, text="Crossing width W (m)").grid(row=0, column=0, sticky="w")
            ttk.Spinbox(xf, from_=2.4, to=10, increment=0.5, width=6, textvariable=self.W).grid(
                row=0, column=1, padx=6)
            ttk.Label(xf, text="typically 3 to 4 m, 2.4 m to 10 m (ARTSM 14.10)", style="Hint.TLabel").grid(
                row=0, column=2, sticky="w")
        else:
            ttk.Checkbutton(xf, text="Draw the all red clearance and datum distances (ARTSM 10.2 to 10.4)",
                            variable=self.clear).grid(row=3, column=0, columnspan=3, sticky="w", pady=(2, 0))
        ttk.Label(xf, text="WAIT HERE sign before the signal (m)").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(xf, from_=3, to=50, increment=1, width=6, textvariable=self.wait).grid(row=1, column=1, padx=6)
        ttk.Label(xf, text="3 m at least", style="Hint.TLabel").grid(row=1, column=2, sticky="w")
        ttk.Checkbutton(xf, text="Add the advance signs (Road Works, Signals Ahead, Road Narrows, End) at D and E, "
                                 "as Safety at Street Works page 65", variable=self.advance).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(2, 0))
        self.road_name.set(next((r[1] for r in self.ROADS if r[0] == self.road.get()), self.ROADS[0][1]))
        theme_tk(self)

    def ok(self):
        try:
            w, wt = float(self.W.get()), float(self.wait.get())
            if w <= 0 or wt < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(self.TITLE, "Type the crossing width W and the WAIT HERE distance in metres.",
                                   parent=self)
            return
        self.extra_opts = {"W": "%g" % w, "wait": "%g" % wt, "advance": "Yes" if self.advance.get() else "No"}
        if not self.CROSSING:
            self.extra_opts = {"wait": "%g" % wt, "advance": self.extra_opts["advance"],
                               "clear": "Yes" if self.clear.get() else "No"}
        super().ok()

    def add_extra(self, res):
        res.update(self.extra_opts)
        self.picked(res)

    def changed(self):
        super().changed()
        try:
            sp = int(self.speed.get())
        except ValueError:
            sp = 30
        if sp > 30 and self.CROSSING:
            self.facts.configure(text=self.facts.cget("text") + "\nARTSM 14.4: portable pedestrian facilities "
                                 "should only be used at 30 mph; above that consider a TTRO.")

    def paint(self, c, kind):
        """A small plan as ARTSM draws it: the works in the top lane, the crossing beside them
        between barriers, two signals for each approach, the pedestrian signals."""
        c.delete("all")
        W, y0, y1 = 270, 30, 78
        ym = (y0 + y1) / 2
        c.create_rectangle(0, y0 - 10, W, y0, fill="#e8e8e8", outline="")
        c.create_rectangle(0, y1, W, y1 + 10, fill="#e8e8e8", outline="")
        c.create_rectangle(0, y0, W, y1, fill="#9a9a9a", outline="")
        for x in range(4, W, 18):
            c.create_line(x, ym, x + 9, ym, fill="white", width=2)
        start = kind == "Start"
        ts, te = (40, 62) if start else (40, 62)
        cx1, cx2 = (62, 84) if start else (192, 214)
        a, b = (96, 182) if start else (70, 182)
        e0 = 214 if not start else 192
        xe = e0 + 22
        c.create_rectangle(cx1, y0, cx2, y1, fill="#b2d2b9", outline="")
        c.create_rectangle(a, y0 + 3, b, ym - 4, fill="#00923f", outline="#e01010", width=2)

        def cone(x, y):
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#e02020", outline="")
        for k_ in range(5):
            t = k_ / 4.0
            cone(ts + t * (te - ts), y0 + t * (ym - 2 - y0))
            cone(e0 + t * (xe - e0), ym - 2 + t * (y0 - ym + 2))
        for x in range(int(te), int(e0), 14):
            cone(x, ym - 2)
        for x in (cx1, cx2):
            c.create_line(x, y0, x, ym - 2, fill="#e01010", width=3, dash=(3, 2))
        if not start:
            c.create_line(a - 3, y0, a - 3, ym - 2, fill="#e01010", width=3, dash=(3, 2))

        def sig(x, y, d):
            c.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#202020")
            c.create_line(x, y, x - 12 * d, y, fill="#202020", width=2, arrow="last")
        sig(ts - 4, y0 - 4, 1); sig(ts + 12, y1 + 4, 1)
        sig(xe + 4, y1 + 4, -1); sig(e0 + 4, ym - 8, -1)

        def ped(x, y, d):
            c.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#202020")
            c.create_line(x, y, x, y + 9 * d, fill="#202020")
            c.create_polygon(x - 3, y + 9 * d, x + 3, y + 9 * d, x, y + 13 * d, fill="white", outline="#202020")
        ped(cx1 + 4, y0 - 4, 1); ped(cx2 - 4, y1 + 4, -1)
        for x, y in ((8, y0 - 6), (W - 8, y1 + 6)):
            c.create_rectangle(x - 4, y - 6, x + 4, y + 6, fill="#e01010", outline="")
        c.create_line(150, 70, 176, 70, fill="white", width=2, arrow="first")


class PlainShuttlePicker(ShuttleWorksPicker):
    """2-way shuttle works with portable signals (ARTSM section 10, page 17): the
    shuttle works layout without the crossing, with the clearance distances."""

    LAYOUTS = [("One", "One signal for each approach", "page 17, as drawn"),
               ("Two", "Two signals for each approach", "page 17 with secondaries (ARTSM 9.1)"),
               ("Side", "With an unsignalled side road", "page 21 (section 11)"),
               ("Multi", "Multi-phase: a signalled side road", "page 25 (section 12)")]
    TITLE = "Street Works: 2-way shuttle works with portable signals"
    CROSSING = False
    HINT = ("Then select the kerb beside the works (or press Enter and draw it), pick the two ends\n"
            "of the works along it and a point on the opposite kerb. A portable signal (or two) for\n"
            "each approach, a WAIT HERE sign before each, a barrier after the works, and the\n"
            "all red clearance distance and the datum distances to the middle of the works.\n"
            "Side road: then pick where it meets the main road at its traffic's left kerb, and where\n"
            "its Road Works sign goes. Multi-phase: pick its stop point at the left kerb and a point\n"
            "up it; its signal and 3-way WAIT HERE are drawn there.")

    def paint(self, c, kind):
        c.delete("all")
        W, y0, y1 = 270, 30, 78
        ym = (y0 + y1) / 2
        c.create_rectangle(0, y0 - 10, W, y0, fill="#e8e8e8", outline="")
        c.create_rectangle(0, y1, W, y1 + 10, fill="#e8e8e8", outline="")
        c.create_rectangle(0, y0, W, y1, fill="#9a9a9a", outline="")
        for x in range(4, W, 18):
            c.create_line(x, ym, x + 9, ym, fill="white", width=2)
        ts, te, a, b, e0, xe = 50, 72, 82, 182, 188, 210
        c.create_rectangle(a, y0 + 3, b, ym - 4, fill="#00923f", outline="#e01010", width=2)

        def cone(x, y):
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#e02020", outline="")
        for k_ in range(5):
            t = k_ / 4.0
            cone(ts + t * (te - ts), y0 + t * (ym - 2 - y0))
            cone(e0 + t * (xe - e0), ym - 2 + t * (y0 - ym + 2))
        for x in range(te, e0, 14):
            cone(x, ym - 2)
        c.create_line(e0 - 3, y0, e0 - 3, ym - 2, fill="#e01010", width=3, dash=(3, 2))

        def sig(x, y, d):
            c.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#202020")
            c.create_line(x, y, x - 12 * d, y, fill="#202020", width=2, arrow="last")
        sig(ts - 4, y0 - 4, 1); sig(xe + 4, y1 + 4, -1)
        if kind == "Two":
            sig(ts + 12, y1 + 4, 1); sig(e0 + 4, ym - 8, -1)
        if kind in ("Side", "Multi"):
            sx = 112 if kind == "Side" else 130                  # the side road, across from the works
            c.create_rectangle(sx, y1, sx + 34, 104, fill="#9a9a9a", outline="")
            if kind == "Side":
                c.create_rectangle(sx + 38, y1 + 12, sx + 48, y1 + 20, fill="#e01010", outline="")
                c.create_polygon(sx + 38, 92, sx + 48, 92, sx + 43, 101, fill="white", outline="#e01010", width=2)
            else:
                c.create_oval(sx + 37, y1 + 9, sx + 43, y1 + 15, fill="#202020")
                c.create_line(sx + 40, y1 + 12, sx + 40, y1 + 24, fill="#202020", width=2, arrow="last")
                c.create_rectangle(sx + 38, 92, sx + 48, 100, fill="#e01010", outline="")
        for x, y in ((26, y0 - 6), (W - 26, y1 + 6)):
            c.create_rectangle(x - 4, y - 6, x + 4, y + 6, fill="#e01010", outline="")
        c.create_line(26, 10, W - 26, 10, fill="#606060", arrow="both", arrowshape=(5, 5, 2))
        c.create_line((a + b) / 2, 10, (a + b) / 2, ym + 8, fill="#606060", dash=(2, 2))
        c.create_oval((a + b) / 2 - 2, ym + 6, (a + b) / 2 + 2, ym + 10, fill="#202020")
        c.create_line(140, 70, 166, 70, fill="white", width=2, arrow="first")


class PedCrossingPicker(StreetWorksPicker):
    """A stand-alone pedestrian crossing with portable signals (ARTSM section 13, page 29):
    no works, so the Setting out site table and the lamps are hidden."""

    LAYOUTS = [("Plain", "Crossing as drawn", "page 29"),
               ("Marked", "With stop lines and studs", "page 29 with 13.8's markings")]
    ROADS = [r for r in StreetWorksPicker.ROADS if r[0] != "D40"]
    TITLE = "Street Works: stand-alone pedestrian crossing"
    PAGE_FROM = "ARTSM guidance "
    HINT = ("Then select the kerb at the crossing (or press Enter and draw it), pick the middle of\n"
            "the crossing on it and a point on the opposite kerb. Two vehicle signals for each\n"
            "approach, a pedestrian signal and push button at each end of the crossing, the\n"
            "pedestrian WAIT HERE signs (7011.2) and Signals Ahead (543). Zig-zags are not drawn.")

    def __init__(self, master, last, on_pick):
        last = dict(last or {})
        last["vehicle"] = "No"
        self.W = tk.StringVar(value=last.get("W", "3.5"))
        self.sig = tk.StringVar(value=last.get("sig", "2.5"))
        self.wait = tk.StringVar(value=last.get("wait", "4"))
        self.adv_d = tk.StringVar(value=last.get("D", "45"))
        self.advance = tk.BooleanVar(value=last.get("advance", "Yes") != "No")
        self.zigzag = tk.BooleanVar(value=last.get("zigzag", "No") == "Yes")
        super().__init__(master, last, on_pick)
        lf = self.veh_box.master
        self.veh_box.grid_remove()
        self.tf.grid_remove()
        for w in self.works_row():
            w.grid_remove()
        for w in self.lamps_row():
            w.grid_remove()
        xf = ttk.Frame(lf)
        xf.grid(row=10, column=0, columnspan=2, sticky="w", padx=4, pady=(4, 0))
        rows = (("Crossing width W (m)", self.W, 2.4, 10, 0.5, "typically 3 to 4 m, 2.4 m to 10 m (ARTSM 13.6)"),
                ("Signals before the crossing (m)", self.sig, 2.5, 10, 0.5, "2.5 m at least"),
                ("WAIT HERE sign before the crossing (m)", self.wait, 3, 10, 0.5, "3 m to 10 m"),
                ("Signals Ahead sign before WAIT HERE (m)", self.adv_d, 10, 200, 5, ""))
        for i, (t, v, lo, hi, inc, h) in enumerate(rows):
            ttk.Label(xf, text=t).grid(row=i, column=0, sticky="w")
            ttk.Spinbox(xf, from_=lo, to=hi, increment=inc, width=6, textvariable=v).grid(row=i, column=1, padx=6)
            ttk.Label(xf, text=h, style="Hint.TLabel").grid(row=i, column=2, sticky="w")
        ttk.Checkbutton(xf, text="Add the Signals Ahead signs (543)", variable=self.advance).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(2, 0))
        ttk.Checkbutton(xf, text="With stop lines and studs: zig-zags too, 8 marks each side (ARTSM 13.8)",
                        variable=self.zigzag).grid(row=5, column=0, columnspan=3, sticky="w")
        self.road_name.set(next((r[1] for r in self.ROADS if r[0] == self.road.get()), self.ROADS[0][1]))
        theme_tk(self)

    def works_row(self):
        rf = self.speed_box.master
        return [w for w in rf.grid_slaves(row=5)]

    def lamps_row(self):
        of = self.pct_box.master.master
        return [w for w in of.grid_slaves(row=0)]

    def changed(self):
        super().changed()
        try:
            sp = int(self.speed.get())
        except ValueError:
            sp = 30
        if hasattr(self, "warn_lbl"):
            self.warn_lbl.destroy()
        if sp > 30:
            self.warn_lbl = ttk.Label(self.speed_box.master, style="Hint.TLabel",
                                      text="ARTSM 13: portable pedestrian facilities should only be used at "
                                           "30 mph; above that consider a TTRO.")
            self.warn_lbl.grid(row=6, column=0, columnspan=4, sticky="w", pady=(4, 0))

    def ok(self):
        try:
            w, sg, wt, d = (float(v.get()) for v in (self.W, self.sig, self.wait, self.adv_d))
            if min(w, sg, wt) <= 0 or d < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(self.TITLE, "Type the crossing width and the distances in metres.", parent=self)
            return
        if wt <= sg:
            messagebox.showwarning(self.TITLE, "The WAIT HERE sign goes before the signals: make its distance "
                                   "from the crossing bigger than theirs.", parent=self)
            return
        r = self.row()
        res = {"layout": self.layout.get(), "road": r[0], "speed": self.speed.get(), "W": "%g" % w,
               "sig": "%g" % sg, "wait": "%g" % wt, "D": "%g" % d, "advance": "Yes" if self.advance.get() else "No",
               "zigzag": "Yes" if self.zigzag.get() else "No",
               "size": str(r[9]), "note": "Yes" if self.note.get() else "No", "signpct": "0"}
        if self.sign_pct_on.get():
            try:
                pct = float(self.sign_pct.get())
                if not 1 <= pct <= 2000:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(self.TITLE, "Type the sign size as a percentage, such as 150 for half "
                                       "as big again.", parent=self)
                return
            res["signpct"] = "%g" % pct
        self.destroy()
        self.on_pick(res)

    def paint(self, c, kind):
        c.delete("all")
        W, y0, y1 = 270, 30, 78
        ym = (y0 + y1) / 2
        c.create_rectangle(0, y0 - 10, W, y0, fill="#e8e8e8", outline="")
        c.create_rectangle(0, y1, W, y1 + 10, fill="#e8e8e8", outline="")
        c.create_rectangle(0, y0, W, y1, fill="#9a9a9a", outline="")
        for x in range(4, W, 18):
            if not 112 < x < 158:
                c.create_line(x, ym, x + 9, ym, fill="white", width=2)
        cx1, cx2 = 120, 150
        c.create_rectangle(cx1, y0, cx2, y1, fill="#b2d2b9", outline="")
        if kind == "Marked":
            for x in (cx1, cx2):
                for y in range(y0 + 3, y1, 6):
                    c.create_rectangle(x - 1, y - 1, x + 1, y + 1, fill="white", outline="")
            c.create_line(90, y0, 90, ym, fill="white", width=3)
            c.create_line(180, ym, 180, y1, fill="white", width=3)
            if self.zigzag.get():
                for x0, d in ((88, -1), (182, 1)):
                    for y in (y0 + 3, ym, y1 - 3):
                        pts = []
                        for k_ in range(7):
                            pts += [x0 + d * k_ * 6, y + (2 if k_ % 2 else -2)]
                        c.create_line(*pts, fill="white")

        def sig(x, y, d):
            c.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#202020")
            c.create_line(x, y, x - 12 * d, y, fill="#202020", width=2, arrow="last")
        sig(108, y0 - 4, 1); sig(108, y1 + 4, 1); sig(162, y1 + 4, -1); sig(162, y0 - 4, -1)

        def ped(x, y, d):
            c.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#202020")
            c.create_line(x, y, x, y + 9 * d, fill="#202020")
            c.create_polygon(x - 3, y + 9 * d, x + 3, y + 9 * d, x, y + 13 * d, fill="white", outline="#202020")
        ped(cx1 + 4, y0 - 4, 1); ped(cx2 - 4, y1 + 4, -1)
        for x, y in ((88, y0 - 14), (182, y1 + 14)):
            c.create_rectangle(x - 4, y - 7, x + 4, y + 7, fill="#e01010", outline="")
        for x, y, d in ((30, y0 - 14, 1), (240, y1 + 14, -1)):
            c.create_polygon(x + 7 * d, y, x - 5 * d, y - 7, x - 5 * d, y + 7, fill="white", outline="#e01010",
                             width=2)


class FootwayWorksPicker(StreetWorksPicker):
    """Footway works from Safety at Street Works: works entirely on the footway (page 33),
    or the footway closed and pedestrians taken along a walkway in the carriageway (page 34)."""

    LAYOUTS = [("Footway", "Works entirely on the footway", "page 33"),
               ("Walkway", "Pedestrians diverted into the carriageway", "page 34")]
    ROADS = [r for r in StreetWorksPicker.ROADS if r[0] != "D40"]
    TITLE = "Street Works: footway works"
    WIDTH_LABEL = "Works width from the back of the footway (m)"
    HINT = ("Then select the kerb beside the works (or press Enter and draw it), pick the two ends\n"
            "of the works along it and a point on the back of the footway; for the walkway, then a\n"
            "point on the opposite kerb. The footway left should be 1.5 m (1.0 m at least); a walkway\n"
            "1.2 m (1.0 m at least), with wheelchair ramps and continuous barriers.")

    def __init__(self, master, last, on_pick):
        last = dict(last or {})
        last["vehicle"] = "No"
        # footway works are about 1 m wide, not the 2.5 m of works in the carriageway
        last.setdefault("works", "1.2" if last.get("layout") == "Walkway" else "1.0")
        super().__init__(master, last, on_pick)
        self.veh_box.grid_remove()
        self.road_name.set(next((r[1] for r in self.ROADS if r[0] == self.road.get()), self.ROADS[0][1]))
        self.changed()

    def changed(self):
        super().changed()
        if not hasattr(self, "speed_box"):
            return
        walk = self.layout.get() == "Walkway"
        for w in self.speed_box.master.grid_slaves(row=5, column=0):
            w.configure(text="Walkway width in the carriageway (m)" if walk else self.WIDTH_LABEL)
        if hasattr(self, "tf"):
            if walk:
                self.tf.grid()
            else:
                self.tf.grid_remove()

    def pick_layout(self, k):
        if k != self.layout.get():
            self.works.set("1.2" if k == "Walkway" else "1.0")
        super().pick_layout(k)

    def paint(self, c, kind):
        c.delete("all")
        W, y0, y1 = 270, 40, 84
        ym = (y0 + y1) / 2
        c.create_rectangle(0, 8, W, y0, fill="#d8d8d8", outline="")          # the footway
        c.create_rectangle(0, y1, W, y1 + 12, fill="#d8d8d8", outline="")
        c.create_rectangle(0, y0, W, y1, fill="#9a9a9a", outline="")
        for x in range(4, W, 18):
            c.create_line(x, ym, x + 9, ym, fill="white", width=2)
        if kind == "Footway":
            c.create_rectangle(100, 9, 180, 26, fill="#96c896", outline="#e01010", width=2)
            c.create_line(100, 28, 180, 28, fill="#e01010", width=2, dash=(4, 2))
            c.create_line(140, 30, 140, y0 - 1, fill="#404040", arrow="both", arrowshape=(4, 4, 2))
        else:
            c.create_rectangle(100, 9, 180, y0, fill="#96c896", outline="#e01010", width=2)
            c.create_rectangle(88, y0 + 1, 192, y0 + 9, fill="#ececec", outline="")
            c.create_line(88, y0 + 10, 192, y0 + 10, fill="#e01010", width=2, dash=(4, 2))
            for x in (86, 186):
                c.create_rectangle(x, y0 - 4, x + 8, y0 + 4, fill="#ffdc00", outline="")
            for k_ in range(5):
                t = k_ / 4.0
                x, y = 40 + t * 44, y0 + t * 14
                c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#e02020", outline="")
            for x in range(96, 192, 12):
                c.create_oval(x - 2, y0 + 12, x + 2, y0 + 16, fill="#e02020", outline="")
            for k_ in range(3):
                t = k_ / 2.0
                x, y = 196 + t * 14, y0 + 14 - t * 14
                c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#e02020", outline="")
            for x in (78, 204):
                c.create_rectangle(x - 4, 14, x + 4, 26, fill="#e01010", outline="")
        c.create_line(150, 76, 176, 76, fill="white", width=2, arrow="first")


class TimingsWindow(tk.Toplevel):
    """Signal timings from the ARTSM Guidance on the Use of Portable Signals, section 19:
    the vehicle all-red clearance from the WAIT HERE to WAIT HERE (or datum) distances,
    with its adjustments, the max and min greens, and the pedestrian timings from the
    crossing length P. Draw puts the table in the drawing."""

    TITLE = "Street Works: signal timings (ARTSM section 19)"
    # 19.1 columns 2 and 3: seconds added for a gradient, by distance band (lower bound)
    COL2 = [(60, 1), (70, 2), (80, 3), (90, 3), (100, 4), (110, 5), (120, 6), (130, 7), (140, 8)]
    COL3 = [(40, 1), (50, 2), (60, 4), (70, 5), (80, 7), (90, 8), (100, 9), (110, 11), (120, 14), (130, 15),
            (140, 16)]
    COL2_LONG = [(150, 9, 12), (200, 13, 16), (250, 17, 20)]
    COL3_LONG = [(150, 17, 22), (200, 23, 30), (250, 31, 37)]
    # 19.3: invitation, blackout, clearance by P band (up to 7.2 m, then 1.2 m steps)
    TSM = [(6, 3, 3), (6, 4, 3), (6, 5, 3), (6, 6, 3), (6, 7, 3), (7, 8, 3), (7, 9, 3), (8, 10, 3), (8, 11, 3),
           (9, 12, 3), (9, 13, 3), (10, 14, 3), (10, 15, 3), (11, None, None), (11, None, None)]
    TFL = [(6, 3, 3), (6, 4, 3), (6, 4, 4), (6, 5, 4), (6, 5, 5), (6, 6, 5), (6, 6, 6), (6, 7, 6), (6, 7, 7),
           (6, 8, 7), (6, 8, 8), (6, 9, 8), (6, 9, 9), (6, 10, 9), (6, 10, 10)]
    GRADES = [("None", "Level or downhill"), ("Up3", "Uphill under 3% (column 2)"), ("Over3", "Uphill over 3% (column 3)")]
    SCHEMES = [("Shuttle", "2-way shuttle works"), ("Multi", "Multi-phase"), ("Stand", "Stand-alone pedestrian crossing")]

    def __init__(self, master, last, on_draw):
        super().__init__(master)
        self.title(self.TITLE)
        self.transient(master)
        self.resizable(False, False)
        self.on_draw = on_draw
        last = dict(last or {})
        self.bind("<Escape>", lambda e: self.destroy())
        self.v = {}
        for k, d in (("allred", "35"), ("d1", ""), ("d2", ""), ("d3", ""), ("P", "")):
            self.v[k] = tk.StringVar(value=last.get(k, d))
        self.scheme = tk.StringVar(value=dict(self.SCHEMES).get(last.get("scheme", "Shuttle"), self.SCHEMES[0][1]))
        self.grade = tk.StringVar(value=dict(self.GRADES).get(last.get("grade", "None"), self.GRADES[0][1]))
        self.turn = tk.StringVar(value=last.get("turn", "0"))
        self.nosight = tk.BooleanVar(value=last.get("nosight") == "Yes")
        self.mph20 = tk.BooleanVar(value=last.get("mph20") == "Yes")
        self.tfl = tk.BooleanVar(value=last.get("tfl") == "Yes")
        f = ttk.LabelFrame(self, text="The scheme and its distances (metres)", padding=6)
        f.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        ttk.Label(f, text="Scheme").grid(row=0, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.scheme, values=[n for _k, n in self.SCHEMES], state="readonly",
                     width=32).grid(row=0, column=1, columnspan=2, sticky="w", padx=6)
        rows = (("allred", "WAIT HERE to WAIT HERE (the longest)", "the all red clearance distance"),
                ("d1", "Datum distance 1", "for datum timing: each WAIT HERE to the datum point"),
                ("d2", "Datum distance 2", ""), ("d3", "Datum distance 3", "multi-phase"),
                ("P", "Crossing length P, kerb to kerb", "where there is a pedestrian crossing"))
        for i, (k, t, h) in enumerate(rows, 1):
            ttk.Label(f, text=t).grid(row=i, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.v[k], width=8).grid(row=i, column=1, sticky="w", padx=6)
            ttk.Label(f, text=h, style="Hint.TLabel").grid(row=i, column=2, sticky="w")
        a = ttk.LabelFrame(self, text="Adjustments", padding=6)
        a.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        ttk.Checkbutton(a, text="No line of sight between the WAIT HERE signs (5 s at least under 40 m)",
                        variable=self.nosight, command=self.update_res).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(a, text="20 mph road: all red up 10%, to the next whole second (19.2)",
                        variable=self.mph20, command=self.update_res).grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Label(a, text="Gradient").grid(row=2, column=0, sticky="w", pady=(4, 0))
        gc = ttk.Combobox(a, textvariable=self.grade, values=[n for _k, n in self.GRADES], state="readonly", width=30)
        gc.grid(row=2, column=1, sticky="w", padx=6, pady=(4, 0))
        ttk.Label(a, text="Turning movements within the scheme").grid(row=3, column=0, sticky="w")
        tc = ttk.Combobox(a, textvariable=self.turn, values=["0", "1", "2"], state="readonly", width=4)
        tc.grid(row=3, column=1, sticky="w", padx=6)
        ttk.Label(a, text="seconds added (19.1)", style="Hint.TLabel").grid(row=3, column=2, sticky="w")
        ttk.Checkbutton(a, text="Pedestrian timings as TfL (SQA-0645) instead of TSM chapter 6",
                        variable=self.tfl, command=self.update_res).grid(row=4, column=0, columnspan=3, sticky="w")
        r = ttk.LabelFrame(self, text="Timings", padding=6)
        r.grid(row=2, column=0, sticky="ew", padx=8, pady=4)
        self.res = ttk.Label(r, text="", justify="left", font=("TkFixedFont", 9))
        self.res.grid(row=0, column=0, sticky="w")
        b = ttk.Frame(self)
        b.grid(row=3, column=0, pady=6)
        ttk.Button(b, text="Draw the table", command=self.draw).pack(side="left", padx=4)
        ttk.Button(b, text="Close", command=self.destroy).pack(side="left", padx=4)
        for var in list(self.v.values()) + [self.scheme, self.grade, self.turn]:
            var.trace_add("write", lambda *a_: self.update_res())
        self.update_res()
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, max(0, master.winfo_pointery() - 200)))
        theme_tk(self)
        self.focus_force()

    @staticmethod
    def num(v):
        try:
            x = float(v)
            return x if x > 0 else None
        except ValueError:
            return None

    @staticmethod
    def ceil(x):
        return int(x) if x == int(x) else int(x) + 1

    def base_allred(self, d):
        if d < 150:
            return int(d // 10) + 1
        for lo, t0 in ((150, 16), (200, 21), (250, 26)):
            if d < lo + 50 or lo == 250:
                return self.ceil(t0 + (d - lo) * 0.08)

    def grade_add(self, d, kind):
        if kind == "None":
            return 0
        short, long_ = (self.COL2, self.COL2_LONG) if kind == "Up3" else (self.COL3, self.COL3_LONG)
        if d >= 150:
            for lo, a0, a1 in long_:
                if d < lo + 50 or lo == 250:
                    return self.ceil(a0 + (a1 - a0) * min(d - lo, 50) / 50.0)
        add = 0
        for lo, a in short:
            if d >= lo:
                add = a
        return add

    def allred(self, d):
        """(seconds, the working) for a distance d"""
        t = self.base_allred(d)
        how = ["%d s for %g m (column 1)" % (t, d)]
        if self.nosight.get() and d < 40 and t < 5:
            t = 5
            how.append("5 s with no line of sight")
        if self.mph20.get():
            t2 = max(t + 1, self.ceil(t * 1.1))
            how.append("%d s on a 20 mph road" % t2)
            t = t2
        g = self.grade_add(d, next(k for k, n in self.GRADES if n == self.grade.get()))
        if g:
            t += g
            how.append("+%d s for the gradient" % g)
        tn = int(self.turn.get() or 0)
        if tn:
            t += tn
            how.append("+%d s for turning" % tn)
        return t, how

    def ped(self, pp):
        i = 0 if pp <= 7.2 else self.ceil(round((pp - 7.2) / 1.2, 6))
        table = self.TFL if self.tfl.get() else self.TSM
        return table[i] if i < len(table) else None

    def lines(self):
        out = []
        scheme = next(k for k, n in self.SCHEMES if n == self.scheme.get())
        d = self.num(self.v["allred"].get())
        tc = None
        if scheme != "Stand" and d:
            if d > 300:
                out.append("WAIT HERE signs %g m apart: the table stops at 300 m (portable signals: 300 m)." % d)
            t, how = self.allred(min(d, 300))
            tc = t
            out.append("All red clearance: %d s  (%s)" % (t, ", ".join(how)))
            for k in ("d1", "d2", "d3"):
                dd = self.num(self.v[k].get())
                if dd:
                    td, _h = self.allred(min(dd, 300))
                    out.append("Datum distance %s, %g m: %d s" % (k[1], dd, td))
            if scheme == "Shuttle":
                mg = 30 if d < 30 else 35 if d <= 75 else 40 if d <= 135 else 45 if d <= 195 else 50
                out.append("Max green: %d s for WAIT HERE signs %g m apart (19.5; 10 to 60 s)" % (mg, d))
            else:
                out.append("Max green: 10 to 60 s, higher on busier approaches; all max greens under 120 s (19.5)")
            out.append("Min green: 12 s (default), 7 s optional, 5 to 15 s if the authority asks (19.5)")
        pp = self.num(self.v["P"].get())
        if pp:
            k = self.ped(pp)
            src = "TfL SQA-0645" if self.tfl.get() else "TSM chapter 6, 1.2 m/s"
            if k is None or k[1] is None:
                out.append("Crossing %g m: over the table, ask the highway authority for the pedestrian timings." % pp)
            else:
                out.append("Pedestrians, P %g m: invitation %d s, blackout %d s, clearance %d s (%s)" % (pp, k[0], k[1],
                                                                                                      k[2], src))
            if scheme == "Stand":
                out.append("Vehicle to pedestrian: all red 3 s, 6 s at most (19.4)")
            elif tc:
                out.append("Vehicle to pedestrian: all red at least %d s, the largest vehicle all red (19.4)" % tc)
        if not out:
            out.append("Type the WAIT HERE to WAIT HERE distance, or the crossing length P.")
        return out

    def update_res(self):
        self.res.configure(text="\n".join(self.lines()))

    def options(self):
        return {"allred": self.v["allred"].get(), "d1": self.v["d1"].get(), "d2": self.v["d2"].get(),
                "d3": self.v["d3"].get(), "P": self.v["P"].get(),
                "scheme": next(k for k, n in self.SCHEMES if n == self.scheme.get()),
                "grade": next(k for k, n in self.GRADES if n == self.grade.get()), "turn": self.turn.get(),
                "nosight": "Yes" if self.nosight.get() else "No", "mph20": "Yes" if self.mph20.get() else "No",
                "tfl": "Yes" if self.tfl.get() else "No"}

    def draw(self):
        txt = ["SIGNAL TIMINGS (ARTSM Guidance on the Use of Portable Signals, section 19): " + self.scheme.get()]
        txt += self.lines()
        txt.append("Check the timings independently before deployment on complex schemes (19.7).")
        st = self.options()
        self.destroy()
        self.on_draw(st, txt)


def goto_image(master):
    """A small button with a target on it, for a row of a list."""
    t, im = THEME, tk.PhotoImage(master=master, width=22, height=18)
    im.put(t["fg_dim"], to=(0, 0, 22, 18))
    im.put(t["button"], to=(1, 1, 21, 17))
    for y in range(18):
        for x in range(22):
            dx, dy = abs(x - 10.5), abs(y - 8.5)
            if 3.6 <= math.hypot(dx, dy) <= 5.2 or min(dx, dy) < 1 and 3.6 < max(dx, dy) < 7.6 or max(dx, dy) < 1:
                im.put(t["accent"], to=(x, y))
    return im


class SavedSignsWindow(tk.Toplevel):
    """The Sign Builder's signs in the open drawing, one row for each place one stands. The button on a row goes to it in
    CADCraft; double-clicking the row opens the sign in the Sign Builder: the one this was opened from, or a new one."""

    def __init__(self, master, builder=None):
        over = builder or master
        super().__init__(over)
        self.builder, self.app, self.rows = builder, master, {}
        self.title("Saved Signs")
        self.transient(over)
        self.bind("<Escape>", lambda e: self.destroy())
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.summary = ttk.Label(self, text="", padding=(8, 6, 8, 2))
        self.summary.grid(row=0, column=0, sticky="w")
        f, self.tv = tree(self, ("Block", "Sign"), (150, 420), height=12)
        f.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        st = ttk.Style(self)
        st.layout("Goto.Treeview", st.layout("Treeview"))
        st.layout("Goto.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
            ("Treeitem.image", {"side": "left", "sticky": ""})]})])
        st.configure("Goto.Treeview", rowheight=24)
        self.pic = goto_image(self)
        self.tv.configure(style="Goto.Treeview", show="tree headings")
        self.tv.column("#0", width=44, minwidth=44, stretch=False, anchor="center")
        self.tv.heading("#0", text="Go to")
        self.tv.tag_configure("gone", foreground=THEME["fg_dim"])
        self.tv.bind("<ButtonRelease-1>", self.click)
        self.tv.bind("<Double-Button-1>", self.double)
        self.tv.bind("<Return>", lambda e: self.pick())
        self.tv.bind("<Motion>", lambda e: self.tv.configure(cursor="hand2" if self.on_button(e) else ""))
        ttk.Label(self, text="Press the button beside a sign to go to it in CADCraft. Double-click a sign to open it.",
                  style="Hint.TLabel").grid(row=2, column=0, sticky="w", padx=8)
        b = ttk.Frame(self)
        b.grid(row=3, column=0, pady=6)
        ttk.Button(b, text="Open", command=self.pick).pack(side="left", padx=4)
        ttk.Button(b, text="Read again", command=self.read).pack(side="left", padx=4)
        ttk.Button(b, text="Close", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (over.winfo_rootx() + 40, over.winfo_rooty() + 60))
        theme_tk(self)
        self.read()

    def read(self, why=""):
        """List the signs of the drawing that is open now."""
        self.summary.configure(text="Reading the drawing...")
        runner = self.app.runner

        def job():
            try:
                runner.bridge.tool("cancel")
                runner.prepare()
                v = runner.bridge.lisp("(ms-built-signs)")
                if not isinstance(v, dict) or v.get("error"):
                    raise RuntimeError("Saved Signs: " + str(v.get("error") if isinstance(v, dict) else v))
            except Exception:
                self.after(0, lambda: self.show(None, ""))
                raise
            found = SB.placed_signs(str(v.get("value")))
            self.after(0, lambda: self.show(found, why))
        runner.submit(job, "Signs read from the drawing")

    def show(self, found, why):
        if not self.winfo_exists():
            return
        self.tv.delete(*self.tv.get_children())
        self.rows = {r["handle"]: r for r in found or []}
        for h, r in self.rows.items():
            self.tv.insert("", "end", iid=h, image=self.pic, tags=() if r["sign"] else ("gone",),
                           values=(r["name"], SB.describe(r["sign"]) if r["sign"] else "Its settings are not on this computer"))
        n = len(self.rows)
        self.summary.configure(text="The drawing could not be read: see the message on the ribbon." if found is None else why + (
            "%d sign%s in this drawing." % (n, "" if n == 1 else "s") if n else "No signs made with the Sign Builder are in this drawing."))

    def on_button(self, e):
        return self.tv.identify_column(e.x) == "#0" and self.tv.identify_region(e.x, e.y) in ("tree", "cell") and self.tv.identify_row(e.y)

    def click(self, e):
        h = self.on_button(e)
        if h:
            self.go(h)

    def double(self, e):
        if self.tv.identify_row(e.y) and not self.on_button(e):
            self.pick()
        return "break"

    def go(self, h):
        """Zoom to a sign, where it is now: it may have been moved since the list was made."""
        r, bridge = self.rows[h], self.app.runner.bridge

        def job():
            v = bridge.lisp("(ms-built-sign (handent %s))" % lisp_str(h))
            now = SB.placed_signs(str(v.get("value") if isinstance(v, dict) else ""))
            if not now or now[0]["name"] != r["name"]:       # erased, or another drawing is open
                self.after(0, lambda: self.winfo_exists() and self.read("That sign is not in the open drawing now. "))
                return
            c, high = SB.sign_view(now[0])
            bridge.tool("execute", command="zoom", params={"mode": "center", "center": c, "height": high})
        self.app.runner.submit(job, "Went to " + r["name"])

    def pick(self):
        sel = self.tv.selection()
        if not sel:
            return
        r = self.rows[sel[0]]
        if not r["sign"]:
            messagebox.showinfo("Saved Signs", "This sign was made on another computer, and its settings are not on this one, "
                                "so it cannot be opened in the Sign Builder.", parent=self)
            return
        self.destroy()
        (self.builder or SignBuilderWindow(self.app)).load(r["sign"], r)


class SignBuilderWindow(tk.Toplevel):
    """Directional signs to TSRGD Schedule 12 (flag, stack and route
    confirmatory signs), laid out to the Traffic Signs Manual chapter 7 by
    SignBuilder.py and checked as you type."""

    ROWS = 6
    STYLE_LABELS = {"plain": "Plain", "green": "Green patch", "blue": "Blue patch"}

    SYM_LABELS = dict([("", "")] + [(k, v[0]) for k, v in SB.SYMBOLS.items()])
    GAIN_LABELS = {"": "None", "left": "On the left", "right": "On the right"}

    def __init__(self, master, kind=None):
        super().__init__(master)
        self.app = master
        self.title("Sign Builder")
        self.transient(master)
        self.bind("<Escape>", lambda e: self.destroy())
        last = dict(master.settings.get("signbuilder") or {})
        if kind and kind != last.get("type"):
            last = {"type": kind, "back": last.get("back", "primary"), "x": last.get("x", 100)}
        self.kind = tk.StringVar(value=SB.SIGN_TYPES.get(last.get("type", "flag")))
        self.back = tk.StringVar(value=SB.BACKS.get(last.get("back", "primary"), SB.BACKS["primary"])[0])
        self.x = tk.StringVar(value=str(last.get("x", 100)))
        self.point = tk.StringVar(value=last.get("point", "right"))
        self.round = tk.BooleanVar(value=last.get("round", True))
        self.junction = tk.StringVar(value=last.get("junction", ""))
        self.header = tk.StringVar(value=last.get("header", ""))
        self.hstyle = tk.StringVar(value=self.STYLE_LABELS[last.get("hstyle", "plain")])
        self.jtype = tk.StringVar(value=SB.JUNCTIONS.get(last.get("junction_type", "junction")))
        self.jdist = tk.StringVar(value=last.get("jdist", ""))
        self.jnum = tk.StringVar(value=last.get("jnum", ""))
        self.gtype = tk.StringVar(value=SB.GANTRY_TYPES.get(last.get("gantry", "drop")))
        self.glanes = tk.StringVar(value=str(last.get("lanes", 1)))
        self.lanew = tk.StringVar(value=str(last.get("lanew", 3.65)))
        self.sky = tk.BooleanVar(value=last.get("sky", False))
        self.dstyle = tk.StringVar(value=SB.DIVERSION_STYLES.get(last.get("style", "arrow")))
        self.gain = tk.StringVar(value=self.GAIN_LABELS.get(last.get("gain", ""), "None"))
        self.busy = False

        top = ttk.LabelFrame(self, text="Sign", padding=6)
        top.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 2))
        ttk.Label(top, text="Type").grid(row=0, column=0, sticky="w")
        ttk.Combobox(top, textvariable=self.kind, values=list(SB.SIGN_TYPES.values()), state="readonly",
                     width=28).grid(row=0, column=1, sticky="w", padx=6)
        self.backl = ttk.Label(top, text="Background")
        self.backl.grid(row=0, column=2, sticky="w", padx=(10, 0))
        self.backbox = ttk.Combobox(top, textvariable=self.back, state="readonly", width=34,
                                    values=[v[0] for k, v in SB.BACKS.items() if k != "diversion"])
        self.backbox.grid(row=0, column=3, sticky="w", padx=6)
        ttk.Label(top, text="x-height (mm)").grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Combobox(top, textvariable=self.x, values=[str(v) for v in SB.STANDARD_X],
                     width=8).grid(row=1, column=1, sticky="w", padx=6, pady=(4, 0))
        self.pointf = ttk.Frame(top)
        self.pointf.grid(row=1, column=2, columnspan=2, sticky="w", padx=(10, 0), pady=(4, 0))
        ttk.Label(self.pointf, text="Points").pack(side="left")
        for v in ("left", "right"):
            ttk.Radiobutton(self.pointf, text=v.capitalize(), value=v, variable=self.point,
                            command=self.show).pack(side="left", padx=(6, 0))
        ttk.Checkbutton(top, text="Round the size up (TSM 2.6)", variable=self.round,
                        command=self.show).grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.extra = ttk.Frame(top)
        self.extra.grid(row=2, column=2, columnspan=2, sticky="w", padx=(10, 0), pady=(4, 0))
        self.jl = ttk.Label(self.extra, text="Junction name")
        self.je = ttk.Entry(self.extra, textvariable=self.junction, width=30)
        self.hl = ttk.Label(self.extra, text="Route number")
        self.he = ttk.Entry(self.extra, textvariable=self.header, width=8)
        self.hs = ttk.Combobox(self.extra, textvariable=self.hstyle, values=list(self.STYLE_LABELS.values()),
                               state="readonly", width=12)
        self.jtl = ttk.Label(self.extra, text="Junction")
        self.jtb = ttk.Combobox(self.extra, textvariable=self.jtype, values=list(SB.JUNCTIONS.values()),
                                state="readonly", width=24)
        self.jdl = ttk.Label(self.extra, text="Distance to junction")
        self.jde = ttk.Entry(self.extra, textvariable=self.jdist, width=8)
        self.jnl = ttk.Label(self.extra, text="Junction no.")
        self.jne = ttk.Entry(self.extra, textvariable=self.jnum, width=5)
        # gantry, diversion and lane gain choices, on a row of their own
        self.extra2 = ttk.Frame(top)
        self.extra2.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        self.gtl = ttk.Label(self.extra2, text="Gantry sign")
        self.gtb = ttk.Combobox(self.extra2, textvariable=self.gtype, values=list(SB.GANTRY_TYPES.values()),
                                state="readonly", width=28)
        self.gll = ttk.Label(self.extra2, text="Lanes covered")
        self.gle = ttk.Spinbox(self.extra2, from_=1, to=4, width=3, textvariable=self.glanes, state="readonly")
        self.lwl = ttk.Label(self.extra2, text="Lane width (m)")
        self.lwe = ttk.Entry(self.extra2, textvariable=self.lanew, width=6)
        self.skyc = ttk.Checkbutton(self.extra2, text="Against open sky (+2 sw, TSM 9.1.9)", variable=self.sky,
                                    command=self.show)
        self.dsl = ttk.Label(self.extra2, text="Layout")
        self.dsb = ttk.Combobox(self.extra2, textvariable=self.dstyle, values=list(SB.DIVERSION_STYLES.values()),
                                state="readonly", width=30)
        self.gnl = ttk.Label(self.extra2, text="Lane gain (TSM 6.4)")
        self.gnb = ttk.Combobox(self.extra2, textvariable=self.gain, values=list(self.GAIN_LABELS.values()),
                                state="readonly", width=14)

        self.nb = ttk.Notebook(self)
        self.nb.grid(row=1, column=0, sticky="ew", padx=6, pady=2)
        self.secs = []
        lsecs = last.get("sections") or []
        for i in range(3):
            ls = lsecs[i] if i < len(lsecs) else {}
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text="Direction %d" % (i + 1))
            s = {"frame": f, "arrow": tk.StringVar(value=ls.get("arrow", ("Ahead", "Left", "Right")[i])),
                 "lanes": tk.StringVar(value=str(ls.get("lanes", 1))),
                 "width": tk.StringVar(value=ls.get("width") or list(SB.ARM_WIDTHS)[0]),
                 "road": tk.BooleanVar(value=ls.get("road", True)),
                 "ntr": tk.BooleanVar(value=ls.get("ntr", False)),
                 "angle": tk.StringVar(value=ls.get("angle") or "Horizontal"),
                 "ring": tk.StringVar(value=ls.get("ring") or list(SB.RINGS)[0]),
                 "panel": tk.StringVar(value=(SB.PANELS.get(ls.get("panel") or "none") or ("None",))[0]
                                       if ls.get("panel") not in (None, "none") else "None"),
                 "rows": []}
            hdr = ttk.Frame(f)
            hdr.grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 4))
            s["hdr"] = hdr
            modef = ttk.Frame(hdr)
            modef.pack(side="left")
            s["arrowf"] = ttk.Frame(modef)
            ttk.Label(s["arrowf"], text="Arrow").pack(side="left")
            s["arrowbox"] = ttk.Combobox(s["arrowf"], textvariable=s["arrow"], values=list(SB.ARROWS),
                                         state="readonly", width=12)
            s["arrowbox"].pack(side="left", padx=6)
            s["mapf"] = ttk.Frame(modef)
            ttk.Label(s["mapf"], text="Route arm").pack(side="left")
            ttk.Combobox(s["mapf"], textvariable=s["width"], values=list(SB.ARM_WIDTHS), state="readonly",
                         width=32).pack(side="left", padx=6)
            ttk.Checkbutton(s["mapf"], text="Stub when no destinations", variable=s["road"],
                            command=self.show).pack(side="left", padx=(4, 0))
            if i:                            # the side arms only
                ttk.Checkbutton(s["mapf"], text="No through road", variable=s["ntr"],
                                command=self.show).pack(side="left", padx=(8, 0))
                s["sidef"] = ttk.Frame(f)
                ttk.Label(s["sidef"], text="Arm angle").pack(side="left")
                ttk.Combobox(s["sidef"], textvariable=s["angle"], values=list(SB.ARM_ANGLES), state="readonly",
                             width=12).pack(side="left", padx=6)
                s["ringl"] = ttk.Label(s["sidef"], text="Leaves from")
                s["ringb"] = ttk.Combobox(s["sidef"], textvariable=s["ring"], values=list(SB.RINGS),
                                          state="readonly", width=16)
            s["lanesf"] = ttk.Frame(modef)
            ttk.Label(s["lanesf"], text="Lanes").pack(side="left", padx=(10, 0))
            ttk.Spinbox(s["lanesf"], from_=1, to=4, width=3, textvariable=s["lanes"],
                        state="readonly").pack(side="left", padx=6)
            ttk.Label(hdr, text="Panel").pack(side="left", padx=(10, 0))
            ttk.Combobox(hdr, textvariable=s["panel"], state="readonly", width=30,
                         values=["None"] + [v[0] for v in SB.PANELS.values() if v]).pack(side="left", padx=6)
            for c, t in enumerate(("Destination (/ for a second line)", "Route no.", "Route style",
                                   "Distance", "Centred", "Symbol (Sch 12 Parts 11, 14)")):
                ttk.Label(f, text=t, style="Hint.TLabel").grid(row=1, column=c, sticky="w", padx=2)
            lrows = ls.get("rows") or []
            for r in range(self.ROWS):
                lr = lrows[r] if r < len(lrows) else {}
                v = {"name": tk.StringVar(value=lr.get("name", "")), "route": tk.StringVar(value=lr.get("route", "")),
                     "rstyle": tk.StringVar(value=self.STYLE_LABELS[lr.get("rstyle", "plain")]),
                     "dist": tk.StringVar(value=lr.get("dist", "")),
                     "centre": tk.BooleanVar(value=bool(lr.get("centre"))),
                     "symbol": tk.StringVar(value=self.SYM_LABELS.get(lr.get("symbol", ""), ""))}
                ttk.Entry(f, textvariable=v["name"], width=30).grid(row=r + 2, column=0, padx=2, pady=1)
                ttk.Entry(f, textvariable=v["route"], width=9).grid(row=r + 2, column=1, padx=2, pady=1)
                ttk.Combobox(f, textvariable=v["rstyle"], values=list(self.STYLE_LABELS.values()),
                             state="readonly", width=12).grid(row=r + 2, column=2, padx=2, pady=1)
                ttk.Entry(f, textvariable=v["dist"], width=7).grid(row=r + 2, column=3, padx=2, pady=1)
                ttk.Checkbutton(f, variable=v["centre"], command=self.show).grid(row=r + 2, column=4, padx=2)
                ttk.Combobox(f, textvariable=v["symbol"], values=list(self.SYM_LABELS.values()),
                             state="readonly", width=24).grid(row=r + 2, column=5, padx=2, pady=1)
                s["rows"].append(v)
                for var in v.values():
                    var.trace_add("write", lambda *a: self.show())
            for var in (s["arrow"], s["panel"], s["lanes"], s["width"], s["angle"], s["ring"]):
                var.trace_add("write", lambda *a: self.show())
            self.secs.append(s)
        ttk.Label(self, text="Distances in miles: 12, 2 1/2 or 2.5. A route number goes on the destination's line; "
                             "type it on a row of its own to put it below.", style="Hint.TLabel"
                  ).grid(row=2, column=0, sticky="w", padx=8)

        pf = ttk.LabelFrame(self, text="Preview", padding=4)
        pf.grid(row=3, column=0, sticky="ew", padx=6, pady=2)
        self.cv = tk.Canvas(pf, width=640, height=280, highlightthickness=0, background="#d8d8d8")
        self.cv.pack()
        self.size = ttk.Label(pf, text="")
        self.size.pack(anchor="w")
        self.msgs = tk.Text(self, height=5, width=90, wrap="word", relief="flat", font="TkDefaultFont")
        self.msgs.grid(row=4, column=0, sticky="ew", padx=6, pady=2)
        b = ttk.Frame(self)
        b.grid(row=5, column=0, pady=6)
        self.ins = ttk.Button(b, text="Insert", command=self.insert)
        self.ins.pack(side="left", padx=4)
        self.rep = ttk.Button(b, command=self.replace)
        self.rep.pack(side="left", padx=4)
        self.tie(None)
        Tooltip(self.rep, "Put this sign in the drawing in place of one that is there, at the same point, angle and scale")
        ttk.Button(b, text="Open a saved sign...", command=self.open_saved).pack(side="left", padx=4)
        ttk.Button(b, text="Clear", command=self.clear).pack(side="left", padx=4)
        ttk.Button(b, text="Close", command=self.destroy).pack(side="left", padx=4)
        for var in (self.kind, self.back, self.x, self.junction, self.header, self.hstyle, self.jtype, self.jdist,
                    self.jnum, self.gtype, self.glanes, self.lanew, self.dstyle, self.gain):
            var.trace_add("write", lambda *a: self.show())
        self.geometry("+%d+%d" % (master.winfo_rootx() + 60, master.winfo_rooty() + 60))
        theme_tk(self)
        t = THEME
        self.msgs.configure(background=t["bg"], foreground=t["fg"])
        self.msgs.tag_configure("error", foreground="#e05252" if t["bg"] < "#8" else "#c0392b")
        self.msgs.tag_configure("warn", foreground="#e0a030" if t["bg"] < "#8" else "#a35f00")
        self.msgs.tag_configure("info", foreground=t["fg_dim"])
        self.show()

    # --- the sign as a dict for SignBuilder ---------------------------------
    def type_key(self):
        return {v: k for k, v in SB.SIGN_TYPES.items()}.get(self.kind.get(), "flag")

    def sign(self):
        rs = {v: k for k, v in self.STYLE_LABELS.items()}
        pk = {v[0]: k for k, v in SB.PANELS.items() if v}
        kind = self.type_key()
        secs = []
        sk = {v: k for k, v in self.SYM_LABELS.items()}
        gt = {v: k for k, v in SB.GANTRY_TYPES.items()}.get(self.gtype.get(), "drop")
        nsec = 3 if kind in ("stack", "lane", "map") else (2 if (kind == "gantry" and gt == "nodrop") else 1)
        for s in self.secs[:nsec]:
            rows = []
            for v in s["rows"]:
                r = {"name": v["name"].get().strip(), "route": v["route"].get().strip().upper(),
                     "rstyle": rs.get(v["rstyle"].get(), "plain"), "dist": v["dist"].get().strip()}
                if v["centre"].get():
                    r["centre"] = True
                if sk.get(v["symbol"].get()):
                    r["symbol"] = sk[v["symbol"].get()]
                if r["name"] or r["route"] or r.get("symbol"):
                    rows.append(r)
            sec = {"rows": rows}
            if kind == "map":
                sec["width"] = s["width"].get()
                sec["road"] = s["road"].get()
                if s["ntr"].get():
                    sec["ntr"] = True
                if "sidef" in s:
                    if s["angle"].get() != "Horizontal":
                        sec["angle"] = s["angle"].get()
                    sec["ring"] = s["ring"].get()
                sec["panel"] = pk.get(s["panel"].get(), "none")
            if kind in ("stack", "lane") or kind == "diversion":
                sec["arrow"] = s["arrow"].get()
            if kind in ("stack", "lane", "gantry"):
                sec["panel"] = pk.get(s["panel"].get(), "none")
            if kind == "lane":
                sec["lanes"] = int(s["lanes"].get() or 1)
            secs.append(sec)
        try:
            x = float(self.x.get())
        except ValueError:
            x = 0
        sign = {"type": kind, "back": {v[0]: k for k, v in SB.BACKS.items()}.get(self.back.get(), "primary"),
                "x": int(x) if x == int(x) else x, "round": self.round.get(), "sections": secs}
        if kind == "flag":
            sign["point"] = self.point.get()
        mway = sign["back"] == "motorway"    # has a junction number but never a junction name
        if kind in ("stack", "lane", "map", "gantry") and not mway and self.junction.get().strip():
            sign["junction"] = self.junction.get().strip()
        if kind == "gantry":
            sign["gantry"] = gt
            if gt == "drop":
                sign["lanes"] = int(self.glanes.get() or 1)
                sign["lanew"] = self.lanew.get().strip()
            if self.sky.get():
                sign["sky"] = True
        if kind == "diversion":
            sign["style"] = {v: k for k, v in SB.DIVERSION_STYLES.items()}.get(self.dstyle.get(), "arrow")
            sign["point"] = self.point.get()
            sign.pop("back", None)
        if kind == "lane":
            g = {v: k for k, v in self.GAIN_LABELS.items()}.get(self.gain.get(), "")
            if g:
                sign["gain"] = g
        if kind == "map":
            sign["junction_type"] = {v: k for k, v in SB.JUNCTIONS.items()}.get(self.jtype.get(), "junction")
        if kind in ("lane", "map", "gantry") and self.jdist.get().strip():
            sign["jdist"] = self.jdist.get().strip()
        if (kind in ("stack", "lane", "map", "gantry") or (kind == "flag" and mway)) and self.jnum.get().strip():
            sign["jnum"] = self.jnum.get().strip()
        if kind == "confirm":
            sign["header"] = self.header.get().strip().upper()
            sign["hstyle"] = rs.get(self.hstyle.get(), "plain")
        return sign

    # --- preview ------------------------------------------------------------
    def show(self):
        kind = self.type_key()
        for w in (self.jl, self.je, self.hl, self.he, self.hs, self.jtl, self.jtb, self.jdl, self.jde,
                  self.jnl, self.jne, self.gtl, self.gtb, self.gll, self.gle, self.lwl, self.lwe, self.skyc,
                  self.dsl, self.dsb, self.gnl, self.gnb):
            w.pack_forget()
        gt = {v: k for k, v in SB.GANTRY_TYPES.items()}.get(self.gtype.get(), "drop")
        dstyle = {v: k for k, v in SB.DIVERSION_STYLES.items()}.get(self.dstyle.get(), "arrow")
        mway = self.back.get() == SB.BACKS["motorway"][0]
        if kind == "diversion":            # always yellow (Sch 13 Part 9): no choice to show
            self.backl.grid_remove(); self.backbox.grid_remove()
        else:
            self.backl.grid(); self.backbox.grid()
        if kind == "map":
            self.jtl.pack(side="left"); self.jtb.pack(side="left", padx=(6, 12))
        if kind in ("stack", "lane", "map", "gantry"):
            if not mway:
                self.jl.pack(side="left"); self.je.pack(side="left", padx=6)
        if kind in ("stack", "lane", "map", "gantry") or (kind == "flag" and mway):
            self.jnl.pack(side="left", padx=(6, 0)); self.jne.pack(side="left", padx=6)
        if kind in ("lane", "map", "gantry"):
            self.jdl.pack(side="left", padx=(6, 0)); self.jde.pack(side="left", padx=6)
        if kind == "gantry":
            self.gtl.pack(side="left"); self.gtb.pack(side="left", padx=6)
            if gt == "drop":
                self.gll.pack(side="left", padx=(6, 0)); self.gle.pack(side="left", padx=6)
                self.lwl.pack(side="left", padx=(6, 0)); self.lwe.pack(side="left", padx=6)
            self.skyc.pack(side="left", padx=(6, 0))
        if kind == "diversion":
            self.dsl.pack(side="left"); self.dsb.pack(side="left", padx=6)
        if kind == "lane":
            self.gnl.pack(side="left"); self.gnb.pack(side="left", padx=6)
        elif kind == "confirm":
            self.hl.pack(side="left"); self.he.pack(side="left", padx=6); self.hs.pack(side="left")
        if kind == "flag" or (kind == "diversion" and dstyle == "point"):
            self.pointf.grid()
        else:
            self.pointf.grid_remove()
        jt = {v: k for k, v in SB.JUNCTIONS.items()}.get(self.jtype.get(), "junction")
        for i, s in enumerate(self.secs):
            if "sidef" in s:
                s["sidef"].grid_remove()
                s["ringl"].pack_forget(); s["ringb"].pack_forget()
                if kind == "map" and jt != "gsj":
                    s["sidef"].grid(row=8 + self.ROWS, column=0, columnspan=4, sticky="w", pady=(4, 0))
                    if jt in ("double", "doublemini"):
                        s["ringl"].pack(side="left", padx=(10, 0)); s["ringb"].pack(side="left", padx=6)
            if kind == "gantry" and gt == "nodrop" and i < 2:
                self.nb.tab(i, state="normal", text=("Ahead (lower sign)", "Exit (upper sign)")[i])
                s["hdr"].grid()
                for w in (s["arrowf"], s["mapf"], s["lanesf"]):
                    w.pack_forget()
            elif kind == "diversion" and i == 0:
                self.nb.tab(i, state="normal", text="Legend")
                s["hdr"].grid()
                for w in (s["arrowf"], s["mapf"], s["lanesf"]):
                    w.pack_forget()
                if dstyle == "arrow":
                    s["arrowf"].pack(side="left")
                    s["arrowbox"].configure(values=list(SB.ARROWS))
            elif kind in ("stack", "lane", "map"):
                text = {"lane": "Lanes %d" % (i + 1), "stack": "Direction %d" % (i + 1), "map": SB.MAP_ARMS[i]}[kind]
                self.nb.tab(i, state="normal", text=text)
                s["hdr"].grid()
                for w in (s["arrowf"], s["mapf"], s["lanesf"]):
                    w.pack_forget()
                if kind == "map":
                    s["mapf"].pack(side="left")
                else:
                    s["arrowf"].pack(side="left")
                if kind == "lane":
                    s["lanesf"].pack(side="left")
                    s["arrowbox"].configure(values=list(SB.LANE_ARROWS))
                    if s["arrow"].get() not in SB.LANE_ARROWS:
                        s["arrow"].set("Ahead")
                elif kind == "stack":
                    s["arrowbox"].configure(values=list(SB.ARROWS))
            else:
                self.nb.tab(i, state="normal" if i == 0 else "hidden", text="Destinations")
                s["hdr"].grid_remove()
        if kind not in ("stack", "lane", "map", "gantry") and self.nb.index("current") != 0:
            self.nb.select(0)
        self.cv.delete("all")
        sign = self.sign()
        try:
            d, W, H, msgs = SB.layout(sign)
        except (ValueError, ZeroDivisionError) as e:
            self.size.configure(text="")
            self.put_msgs([("info", str(e))])
            self.ok = False
            return
        cw, ch = int(self.cv["width"]), int(self.cv["height"])
        k = min((cw - 20) / W, (ch - 20) / H)
        ox, oy = (cw - W * k) / 2, (ch + H * k) / 2
        for col, pts in d.fills:
            flat = []
            for px, py in SB.expand(pts):
                flat += [ox + px * k, oy - py * k]
            self.cv.create_polygon(flat, fill="#%02x%02x%02x" % SB.RGB[col], outline="")
        fonts = {}
        fams = set(tkfont.families(self))
        real = {"TM": "Transport" in fams and SB.find_font("medium"),
                "TH": "Transport Heavy" in fams and SB.find_font("heavy")}
        for chr_, cx, by, font, col, *sc in d.chars:
            # Tk sizes by the font size: capitals are 0.745 of it in Transport, 0.716 in Arial
            size = max(1, int(round(SB.CAP * k * (sc[0] if sc else 1.0) / (0.745 if real[font] else 0.716))))
            key = (font, size)
            if key not in fonts:
                if real[font]:
                    fonts[key] = tkfont.Font(family="Transport" if font == "TM" else "Transport Heavy", size=-size)
                else:
                    fonts[key] = tkfont.Font(family="Arial", size=-size,
                                             weight="normal" if font == "TM" else "bold")
            fo = fonts[key]
            self.cv.create_text(ox + cx * k, oy - by * k + fo.metrics("descent"), text=chr_, font=fo,
                                fill="#%02x%02x%02x" % SB.RGB[col], anchor="s")
        x = float(sign.get("x") or 100)
        self.size.configure(text="%s, %.0f mm wide by %.0f mm high (%.1f by %.1f stroke widths)" % (
            SB.SIGN_TYPES[kind], W * x / 4, H * x / 4, W, H))
        if not (SB.find_font("medium") and SB.find_font("heavy")):
            msgs.append(("info", "The preview and the drawing use Arial: the Transport fonts are not installed. "
                                 "The letter spacing follows the Transport tiles all the same."))
        self.put_msgs(msgs or [("info", "No problems found with TSRGD Schedule 12 or TSM chapter 7.")])
        self.ok = not any(m[0] == "error" for m in msgs)

    def put_msgs(self, msgs):
        self.msgs.configure(state="normal")
        self.msgs.delete("1.0", "end")
        mark = {"error": "Error: ", "warn": "Warning: ", "info": ""}
        for lvl, t in msgs:
            self.msgs.insert("end", mark[lvl] + t + "\n", lvl)
        self.msgs.configure(state="disabled")

    # --- buttons ------------------------------------------------------------
    def load(self, sign, placed=None):
        self.tie(placed)
        rs = self.STYLE_LABELS
        self.kind.set(SB.SIGN_TYPES.get(sign.get("type"), SB.SIGN_TYPES["flag"]))
        self.back.set(SB.BACKS.get(sign.get("back"), SB.BACKS["primary"])[0])
        self.x.set(str(sign.get("x", 100)))
        self.point.set(sign.get("point", "right"))
        self.round.set(sign.get("round", True))
        self.junction.set(sign.get("junction", ""))
        self.header.set(sign.get("header", ""))
        self.hstyle.set(rs.get(sign.get("hstyle", "plain"), "Plain"))
        self.jtype.set(SB.JUNCTIONS.get(sign.get("junction_type", "junction")))
        self.jdist.set(sign.get("jdist", ""))
        self.jnum.set(sign.get("jnum", ""))
        self.gtype.set(SB.GANTRY_TYPES.get(sign.get("gantry", "drop")))
        self.glanes.set(str(sign.get("lanes", 1)))
        self.lanew.set(str(sign.get("lanew", 3.65)))
        self.sky.set(sign.get("sky", False))
        self.dstyle.set(SB.DIVERSION_STYLES.get(sign.get("style", "arrow")))
        self.gain.set(self.GAIN_LABELS.get(sign.get("gain", ""), "None"))
        secs = sign.get("sections") or []
        for i, s in enumerate(self.secs):
            ls = secs[i] if i < len(secs) else {}
            s["arrow"].set(ls.get("arrow", ("Ahead", "Left", "Right")[i]))
            s["lanes"].set(str(ls.get("lanes", 1)))
            s["width"].set(ls.get("width") or list(SB.ARM_WIDTHS)[0])
            s["road"].set(ls.get("road", True))
            s["ntr"].set(ls.get("ntr", False))
            s["angle"].set(ls.get("angle") or "Horizontal")
            s["ring"].set(ls.get("ring") or list(SB.RINGS)[0])
            p = SB.PANELS.get(ls.get("panel") or "none")
            s["panel"].set(p[0] if p else "None")
            rows = ls.get("rows") or []
            for j, v in enumerate(s["rows"]):
                r = rows[j] if j < len(rows) else {}
                v["name"].set(r.get("name", "")); v["route"].set(r.get("route", ""))
                v["rstyle"].set(rs.get(r.get("rstyle", "plain"), "Plain")); v["dist"].set(r.get("dist", ""))
                v["centre"].set(bool(r.get("centre")))
                v["symbol"].set(self.SYM_LABELS.get(r.get("symbol", ""), ""))
        self.show()

    def clear(self):
        self.tie(None)
        for s in self.secs:
            for v in s["rows"]:
                v["name"].set(""); v["route"].set(""); v["dist"].set(""); v["rstyle"].set("Plain")
                v["centre"].set(False); v["symbol"].set("")
        self.junction.set(""); self.header.set(""); self.jnum.set(""); self.jdist.set("")
        self.show()

    def open_saved(self):
        SavedSignsWindow(self.app, self)

    def insert(self):
        self.put(False)

    def replace(self):
        self.put(True)

    def tie(self, placed):
        """The sign in the drawing that Replace changes: the one this was opened from, or None to click one."""
        self.placed = placed
        if self.winfo_exists():
            self.rep.configure(text="Replace this sign" if placed else "Replace a sign...")

    def put(self, replace):
        """Draw the sign, then place it, or put it where a sign in the drawing is."""
        if self.busy:
            return
        self.show()
        if not getattr(self, "ok", False):
            if not SB.layout_ok(self.sign()):
                messagebox.showwarning("Sign Builder", "Enter the sign's destinations first.", parent=self)
                return
            if not messagebox.askyesno("Sign Builder", "The sign breaks the rules listed under the preview. "
                                       "%s it anyway?" % ("Use" if replace else "Insert"), parent=self):
                return
        sign, old = self.sign(), self.placed if replace else None
        self.app.settings["signbuilder"] = sign
        save_ribbon_settings(self.app.settings)
        runner = self.app.runner
        cli = runner.bridge.cli
        self.busy = True
        for b in (self.ins, self.rep):
            b.configure(state="disabled")
        self.app.set_status("Drawing the sign...", False)

        def at(h):
            v = runner.bridge.lisp("(ms-built-sign (handent %s))" % lisp_str(h))
            return (SB.placed_signs(str(v.get("value") if isinstance(v, dict) else "")) or [None])[0]

        def job():
            try:
                if old:
                    runner.bridge.tool("cancel")
                    runner.prepare()
                    now = None                       # the one before it is there again after an Undo
                    for r in (old, old.get("was")):
                        now = now or (r and (at(r["handle"]) or {}).get("name") == r["name"] and r)
                    if not now:                      # erased, or another drawing is open
                        self.after(0, lambda: self.tie(None))
                        raise RuntimeError("That sign is not in the open drawing now. Press Replace a sign... and click one")
                path = SB.save_sign(sign, cli)[0]
            finally:
                self.after(0, self.done)
            runner.bridge.tool("cancel")
            runner.prepare()
            ready = "(setq *MS-SIGN-FILE* %s *MS-SIGN-NAME* %s *MS-SIGN-OLD* %%s *MS-SIGN-NEW* nil)" % (
                lisp_str(path.replace("\\", "/")).replace("%", "%%"),
                lisp_str(os.path.splitext(os.path.basename(path))[0]).replace("%", "%%"))
            runner.bridge.lisp(ready % (lisp_str(now["handle"]) if old else "nil"))
            if not old:
                runner.remember("MSSignReplace" if replace else "MSSignInsert", ready % "nil")
            runner.bridge.tool("command_line", text="MSSignReplace" if replace else "MSSignInsert")
            if old:
                v = runner.bridge.lisp('(if *MS-SIGN-NEW* *MS-SIGN-NEW* "")')
                new = at(str(v.get("value") if isinstance(v, dict) else "").strip('"'))
                if not new:
                    raise RuntimeError("The sign could not be replaced. Is its layer locked?")
                new["was"] = now
                self.after(0, lambda: self.tie(new))
        runner.submit(job, "Sign Builder: the sign is replaced" if old else
                      "Sign Builder: click the sign to replace in CADCraft" if replace else
                      "Sign Builder: pick the point for the sign in CADCraft")

    def done(self):
        self.busy = False
        try:
            for b in (self.ins, self.rep):
                b.configure(state="normal")
        except tk.TclError:
            pass


class StageModelWindow(tk.Toplevel):
    """The stages in the drawing's Traffic Model, as a stage diagram: pictures of the boxes first, then drawn with the Staging tab's blocks."""

    def __init__(self, master, model, last, on_draw):
        super().__init__(master)
        self.title("Stage Diagram from Model")
        self.transient(master)
        self.resizable(False, False)
        self.m, self.on_draw, self.tiles = model, on_draw, {}
        import signals
        import stage_diagram
        self.sd = stage_diagram
        size = lambda key: max(num_or(get_setting(key, "100"), 100.0), 1.0)
        self.arrow, self.letter = size("StageArrowScale") / size("StageBoxScale"), size("StageLetterScale") / size("StageBoxScale")
        js = sorted(model.kind("junc"), key=lambda j: j["no"])
        ready = [j for j in js if stage_diagram.periods(model, j["id"])]
        self.jid = (ready or js)[0]["id"]
        if len(js) > 1:
            f = ttk.LabelFrame(self, text="Junction", padding=4)
            f.pack(fill="x", padx=8, pady=(8, 0))
            for n, j in enumerate(js):
                b = tk.Button(f, text="J%d  %s" % (j["no"], j["name"]), relief="flat", padx=8, pady=3, command=lambda i=j["id"]: self.choose(i))
                b.grid(row=n // 4, column=n % 4, padx=2, pady=2, sticky="ew")
                self.tiles[j["id"]] = b
        self.cv = tk.Canvas(self, width=640, height=200, highlightthickness=0)
        self.cv.pack(padx=8, pady=8)
        self.note = ttk.Label(self, text="", style="Hint.TLabel", justify="left", wraplength=620)
        self.note.pack(anchor="w", padx=10)
        f = ttk.Frame(self)
        f.pack(fill="x", padx=8, pady=8)
        self.red = tk.BooleanVar(value=bool((last or {}).get("red")))
        self.per = tk.StringVar(value=str((last or {}).get("per", 4)))
        ttk.Label(f, text="Boxes in a row").pack(side="left")
        ttk.Spinbox(f, from_=1, to=32, width=4, textvariable=self.per).pack(side="left", padx=(4, 14))
        ttk.Checkbutton(f, text="With the all red stage (0)", variable=self.red, command=self.show).pack(side="left")
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side="right")
        self.draw = ttk.Button(f, text="Draw", command=self.ok)
        self.draw.pack(side="right", padx=6)
        self.per.trace_add("write", lambda *a: self.show())
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        self.show()
        self.update_idletasks()                                 # near the button, and all of it on the screen
        x, y = master.winfo_pointerx() - 40, master.winfo_pointery() + 10
        self.geometry("+%d+%d" % (max(min(x, self.winfo_screenwidth() - self.winfo_reqwidth() - 10), 0),
                                  max(min(y, self.winfo_screenheight() - max(self.winfo_reqheight(), 640) - 40), 0)))
        self.focus_force()

    def row(self): return min(max(int(num_or(self.per.get(), 4)), 1), 32)

    def choose(self, jid):
        self.jid = jid
        self.show()

    def show(self):
        for i, b in self.tiles.items():
            b.ms_selected = i == self.jid
        theme_tk(self)
        self.boxes, self.lay = self.sd.boxes(self.m, self.jid, self.red.get(), self.arrow, self.letter)
        c, box = self.cv, self.sd.BOX
        c.delete("all")
        self.draw.state(["!disabled" if self.boxes else "disabled"])
        if not self.boxes:
            c.configure(height=60)
            c.create_text(320, 30, text="This junction has no stages yet. In the Traffic Model, press Signals, then Suggest.", fill=THEME["fg"])
            self.note.configure(text="")
            return
        spots = self.sd.grid(self.boxes, self.row())
        cols, rows = max(s[0] for s in spots) + 1, max(s[1] for s in spots) + 1
        w = min(632 // cols, 190, max(470 // rows, 60))
        z, x0 = w / box, (640 - w * cols) // 2
        size = -max(int(self.lay["high"] * z * 1.35), 6)
        top = 10 - size
        c.configure(height=w * rows + top + 4)
        c.create_text(x0 + w * (max(s[0] for s in spots if not s[1]) + 1) / 2, top / 2, text=self.sd.title(self.m, self.jid), fill=THEME["fg"], font=("Arial", size))
        for b, (i, r) in zip(self.boxes, spots):
            x, y = x0 + i * w, top + (r + 1) * w
            k = self.sd.CORNER * z
            c.create_rectangle(x, y - w, x + w, y, fill="#ffffff", outline="#30343a")
            c.create_rectangle(x, y - w, x + k, y - w + k, outline="#30343a")
            c.create_text(x + k / 2, y - w + k / 2, text=str(b["no"]), fill="#000000", font=("Arial", -max(int(3 * z), 6)))
            for name, bx, by, a in b["blocks"]:
                a = math.radians(a)
                for ln in self.sd.LINES[name]:
                    pts = [self.sd.turn((p[0] * self.lay["scale"], p[1] * self.lay["scale"]), a) for p in ln]
                    c.create_line([v for p in pts for v in (x + (bx + p[0]) * z, y - (by + p[1]) * z)],
                                  fill="#10a030" if name.startswith("GA") else "#e02020", width=2 if w > 110 else 1)
            for p, lx, ly in b["letters"]:
                c.create_text(x + lx * z, y - ly * z, text=p, fill="#000000", font=("Arial", size))
        extra = "".join(" Stage%s %s %s only in the %s." % ("s" if len(n) > 1 else "", " and ".join(filter(None, (", ".join(map(str, n[:-1])), str(n[-1])))),
                                                            "are" if len(n) > 1 else "is", p) for p, n in self.sd.whose(self.m, self.jid))
        self.note.configure(text="Numbered as Controller Forms numbers them." + extra
                            + (" Some symbols are close together: move them once they are drawn." if self.lay["clash"] else ""))

    def ok(self):
        if self.boxes:
            code, keep = self.sd.lisp(self.boxes, self.lay, self.row(), self.sd.title(self.m, self.jid)), {"red": self.red.get(), "per": self.row()}
            self.destroy()
            self.on_draw(code, keep)


def num_or(v, d):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


class ASLPicker(tk.Toplevel):
    """Advanced stop lines (TSM chapter 6, 12.14; diagrams 1001.2, 1001.2A and 1001.2B):
    the approach for the cyclists as pictures, the distances and the markings."""

    KINDS = [("Lane", "Nearside cycle lane", "Diagram 1001.2"), ("Central", "Central cycle lane", "TSM 6, 12.14.6"),
             ("Gate", "Gate", "Diagram 1001.2A"), ("None", "No lane or gate", "Diagram 1001.2B")]

    def __init__(self, master, last, on_pick):
        super().__init__(master)
        self.title("Advanced Stop Line")
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        last = dict(last or {})
        num = lambda key, d: get_setting(key, d).strip() or d
        self.kind = last.get("approach", "Lane")
        self.v = {"depth": tk.StringVar(value=last.get("depth", num("ASLDepth", "5"))),
                  "width": tk.StringVar(value=last.get("width", num("ASLLaneWidth", "1.5"))),
                  "length": tk.StringVar(value=last.get("length", num("ASLLaneLength", "10"))),
                  "centralwidth": tk.StringVar(value=last.get("centralwidth", "2"))}
        self.stopline = tk.StringVar(value=last.get("stopline", "300" if num("ASLStopLine", "200").startswith("3") else "200"))
        self.lanetype = tk.StringVar(value=last.get("lanetype", "Advisory"))
        self.surf = tk.StringVar(value=last.get("surfacing", num("ASLSurfacing", "None").capitalize()))
        if self.surf.get() not in ("None", "Green", "Red"):
            self.surf.set("None")
        self.centre = tk.BooleanVar(value=last.get("centreline", num("ASLCentreLine", "Yes")).lower() != "no")
        self.tiles = {}
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        tf = ttk.LabelFrame(self, text="Approach for the cyclists: click a picture", padding=4)
        tf.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 2))
        for i, (k, t, h) in enumerate(self.KINDS):
            f = tk.Frame(tf, highlightthickness=3, cursor="hand2")
            f.grid(row=i // 2, column=i % 2, padx=4, pady=2, sticky="n")
            c = tk.Canvas(f, width=230, height=110, highlightthickness=0, cursor="hand2")
            c.pack(padx=2, pady=2)
            lb = tk.Label(f, text=t, font=("TkDefaultFont", 10, "bold"))
            lb.pack()
            hl = tk.Label(f, text=h, font=("TkDefaultFont", 8))
            hl.pack(pady=(0, 2))
            for w in (f, c, lb, hl):
                w.bind("<Button-1>", lambda e, k=k: self.choose(k))
                w.bind("<Double-Button-1>", lambda e, k=k: (self.choose(k), self.ok()))
            self.tiles[k] = (f, c)
        of = ttk.LabelFrame(self, text="Sizes and markings", padding=6)
        of.grid(row=1, column=0, sticky="ew", padx=6, pady=2)
        self.rows = {}
        def row(r, key, text, hint, widget):
            l1 = ttk.Label(of, text=text); l1.grid(row=r, column=0, sticky="w", pady=1)
            widget.grid(row=r, column=1, sticky="w", padx=6, pady=1)
            l2 = ttk.Label(of, text=hint, style="Hint.TLabel"); l2.grid(row=r, column=2, sticky="w")
            self.rows[key] = (l1, widget, l2)
        row(0, "depth", "Stop lines apart (m)", "4 to 7.5 m (TSM 6, 12.14.5)",
            ttk.Spinbox(of, from_=4.0, to=7.5, increment=0.5, width=6, textvariable=self.v["depth"]))
        row(1, "stopline", "Stop line width (mm)", "diagram 1001",
            ttk.Combobox(of, textvariable=self.stopline, values=["200", "300"], state="readonly", width=5))
        row(2, "width", "Lane width (m)", "1.5 m or more is preferred (12.14.2)",
            ttk.Entry(of, textvariable=self.v["width"], width=7))
        row(3, "centralwidth", "Central lane width (m)", "2 m at least (12.14.6)",
            ttk.Entry(of, textvariable=self.v["centralwidth"], width=7))
        row(4, "length", "Lane length (m)", "behind the first stop line",
            ttk.Entry(of, textvariable=self.v["length"], width=7))
        lt = ttk.Frame(of)
        for t in ("Advisory", "Mandatory"):
            ttk.Radiobutton(lt, text=t, value=t, variable=self.lanetype, command=self.show).pack(side="left", padx=(0, 8))
        row(5, "lanetype", "Cycle lane", "advisory 1004 (dashed), mandatory 1049B", lt)
        row(6, "surfacing", "Coloured surfacing", "of the waiting area and the lane",
            ttk.Combobox(of, textvariable=self.surf, values=["None", "Green", "Red"], state="readonly", width=7))
        ttk.Checkbutton(of, text="Line along the centre of the road between the stop lines (untick beside a kerb)",
                        variable=self.centre).grid(row=7, column=0, columnspan=3, sticky="w", pady=(2, 0))
        for var in list(self.v.values()) + [self.surf, self.stopline]:
            var.trace_add("write", lambda *a: self.show())
        self.hint = ttk.Label(self, text="", style="Hint.TLabel", justify="left")
        self.hint.grid(row=2, column=0, padx=8, pady=4, sticky="w")
        b = ttk.Frame(self)
        b.grid(row=3, column=0, pady=6)
        ttk.Button(b, text="Draw", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.show()
        self.focus_force()

    @staticmethod
    def f(v, d):
        try:
            return float(v)
        except ValueError:
            return d

    def choose(self, k):
        self.kind = k
        self.show()

    def paint(self, c, k):
        """A plan of the approach: the kerb along the bottom, traffic going up."""
        c.delete("all")
        fg, dim, acc = THEME["fg"], THEME["fg_dim"], THEME["accent"]
        x0, x1, ys, yb = 40, 190, 26, 58          # the approach, the front and back stop lines
        surf = {"Green": "#5cb85c", "Red": "#d9534f"}.get(self.surf.get())
        if surf:
            c.create_rectangle(x0, ys, x1, yb, fill=surf, outline="")
        c.create_line(x0, 4, x0, 106, fill=dim)                  # the kerb (left) and the centre (right)
        for y in range(4, 106, 12):
            c.create_line(x1, y, x1, y + 6, fill=dim)
        w = 4 if self.stopline.get() == "300" else 3
        lw = 28 if k == "Central" else 26
        if k == "Central":
            l0, l1 = (x0 + x1) / 2 - lw / 2, (x0 + x1) / 2 + lw / 2
        else:
            l0, l1 = x0, x0 + lw
        c.create_line(x0, ys, x1, ys, fill=fg, width=w)
        if k in ("Lane", "Central", "Gate"):
            if l0 > x0:
                c.create_line(x0, yb, l0, yb, fill=fg, width=w)
            c.create_line(l1, yb, x1, yb, fill=fg, width=w)
        else:
            c.create_line(x0, yb, x1, yb, fill=fg, width=w)
        if k in ("Lane", "Central"):
            if surf:
                c.create_rectangle(l0, yb, l1, 106, fill=surf, outline="")
            dash = () if self.lanetype.get() == "Mandatory" and k == "Lane" else (6, 3)
            for x in ((l0, l1) if k == "Central" else (l1,)):
                c.create_line(x, yb, x, 106, fill=fg, width=2, dash=dash)
            c.create_text((l0 + l1) / 2, 88, text="↑", fill=fg, font=("TkDefaultFont", 11, "bold"))
        if k == "Gate":
            c.create_line(l1, yb, x0, yb + (l1 - x0), fill=fg, width=2, dash=(6, 3))
        c.create_text((x0 + x1) / 2, (ys + yb) / 2, text="○—○", fill=fg, font=("TkDefaultFont", 9))
        if self.centre.get():
            c.create_line(x1, ys, x1, yb, fill=fg, width=1)
        c.create_line(x1 + 14, ys, x1 + 14, yb, fill=acc, arrow="both", arrowshape=(5, 5, 2))
        c.create_text(x1 + 26, (ys + yb) / 2, text="%g" % self.f(self.v["depth"].get(), 5), fill=acc,
                      font=("TkDefaultFont", 8))

    def show(self):
        k = self.kind
        for key, (f, c) in self.tiles.items():
            col = THEME["accent"] if key == k else THEME["bg"]
            f.configure(highlightbackground=col, highlightcolor=col)
            self.paint(c, key)
        need = {"width": k in ("Lane", "Gate"), "centralwidth": k == "Central", "length": k in ("Lane", "Central"),
                "lanetype": k == "Lane"}
        for key, on in need.items():
            for w in self.rows[key]:
                if on:
                    w.grid()
                else:
                    w.grid_remove()
        self.rows["width"][0].configure(text="Gate width (m)" if k == "Gate" else "Lane width (m)")
        self.hint.configure(text="Then select the nearside kerb for the lines to follow it, curved or straight (or press\n"
                                 "Enter for a straight kerb), and pick the front stop line at the nearside kerb and at the\n"
                                 "centre line (or offside edge)" +
                                 (", then the middle of the central lane (Enter for the middle\nof the approach)."
                                  if k == "Central" else "."))

    def ok(self):
        d = self.f(self.v["depth"].get(), None)
        if d is None or not 4.0 <= d <= 7.5:
            messagebox.showwarning("Advanced Stop Line", "The stop lines must be 4 m to 7.5 m apart.", parent=self)
            return
        r = {"approach": self.kind, "depth": "%g" % d, "stopline": self.stopline.get(),
             "surfacing": self.surf.get(), "centreline": "Yes" if self.centre.get() else "No"}
        if self.kind in ("Lane", "Gate"):
            w = self.f(self.v["width"].get(), None)
            if w is None or w < 1.0:
                messagebox.showwarning("Advanced Stop Line", "The width must be 1 m at least.", parent=self)
                return
            r["width"] = "%g" % w
        if self.kind == "Central":
            w = self.f(self.v["centralwidth"].get(), None)
            if w is None or w < 2.0:
                messagebox.showwarning("Advanced Stop Line", "A central cycle lane must be 2 m wide at least.", parent=self)
                return
            r["centralwidth"] = "%g" % w
        if self.kind in ("Lane", "Central"):
            ln = self.f(self.v["length"].get(), None)
            if ln is None or ln < 1.0:
                messagebox.showwarning("Advanced Stop Line", "The lane must be 1 m long at least.", parent=self)
                return
            r["length"] = "%g" % ln
        if self.kind == "Lane":
            r["lanetype"] = self.lanetype.get()
        self.destroy()
        self.on_pick(r)


class ZigZagPicker(tk.Toplevel):
    """The options of Zig-Zags, as pictures: terminal lines at the far end only
    or at both ends, and the number of marks fitted to the kerb or set."""

    def __init__(self, master, last, on_pick):
        super().__init__(master)
        self.title("Zig-Zags")
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        last = tuple(last or ("No", None)) + ("Kerb", "No")[len(tuple(last or ("No", None))) - 2:]
        self.term = last[0]
        self.fit = last[1] is None
        self.pos = last[2]
        self.flip = tk.BooleanVar(value=last[3] == "Yes")
        self.marks = tk.IntVar(value=last[1] or 8)
        self.block = get_setting("ZigZagBlock", "No").strip().lower() == "yes"
        self.tiles = {}
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        pf = ttk.LabelFrame(self, text="Position", padding=4)
        pf.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 2))
        self.tile(pf, 0, ("pos", "Kerb"), "Along a kerb",
                  "Zig-Zags from the Kerb out from it", lambda c: self.draw(c, centre=False))
        cf = self.tile(pf, 1, ("pos", "Centre"), "On the centre line",
                       "Centred on the line, as at a crossing", lambda c: self.draw(c, centre=True))
        self.flip_box = ttk.Checkbutton(cf, text="Flip: start on the other side", variable=self.flip,
                                        command=lambda: self.choose(("pos", "Centre")))
        self.flip_box.pack(pady=(0, 4))
        lf = ttk.LabelFrame(self, text="Terminal lines", padding=4)
        lf.grid(row=1, column=0, sticky="ew", padx=6, pady=2)
        self.tile(lf, 0, ("term", "No"), "At the far end only",
                  "There is a stop or give way line at the start", lambda c: self.draw(c, stop=True, start=False))
        self.tile(lf, 1, ("term", "Yes"), "At both ends",
                  "No stop or give way line at the start", lambda c: self.draw(c, stop=False, start=True))
        mf = ttk.LabelFrame(self, text="Number of marks", padding=4)
        mf.grid(row=2, column=0, sticky="ew", padx=6, pady=2)
        self.tile(mf, 0, ("fit", True), "Fit the length picked",
                  "As many marks as fit between the start and end", lambda c: self.draw(c, dim=True))
        f = self.tile(mf, 1, ("fit", False), "Set the number",
                      "2 to 18 marks; 8 is standard", lambda c: self.draw(c, n=True))
        sp = ttk.Spinbox(f, from_=2, to=18, width=4, textvariable=self.marks, state="readonly",
                         command=lambda: self.choose(("fit", False)))
        sp.pack(pady=(0, 4))
        sp.bind("<Button-1>", lambda e: self.choose(("fit", False)), add="+")
        bf = ttk.LabelFrame(self, text="Draw as", padding=4)
        bf.grid(row=3, column=0, sticky="ew", padx=6, pady=2)
        self.tile(bf, 0, ("block", False), "Separate lines",
                  "Each mark and terminal line on its own", lambda c: self.draw(c))
        self.tile(bf, 1, ("block", True), "One block",
                  "Also for Complete and Zebra Crossings", lambda c: self.draw(c, box=True))
        ttk.Label(self, text="Then select the kerb or centre line to follow and pick the start and the end along it;\n"
                             "beside a kerb, also pick the side the road is on. The line can be curved.",
                  style="Hint.TLabel").grid(row=4, column=0, padx=8, pady=4, sticky="w")
        b = ttk.Frame(self)
        b.grid(row=5, column=0, pady=6)
        ttk.Button(b, text="Draw", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.show()
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.show()
        self.focus_force()

    def tile(self, parent, col, key, title, hint, paint):
        f = tk.Frame(parent, highlightthickness=3, cursor="hand2")
        f.grid(row=0, column=col, padx=4, pady=2, sticky="n")
        c = tk.Canvas(f, width=230, height=70, highlightthickness=0, cursor="hand2")
        c.pack(padx=2, pady=2)
        lb = tk.Label(f, text=title, font=("TkDefaultFont", 10, "bold"))
        lb.pack()
        hl = tk.Label(f, text=hint, font=("TkDefaultFont", 8))
        hl.pack(pady=(0, 2))
        for w in (f, c, lb, hl):
            w.bind("<Button-1>", lambda e: self.choose(key))
            w.bind("<Double-Button-1>", lambda e: (self.choose(key), self.ok()))
        self.tiles[key] = (f, c, paint)
        return f

    def draw(self, c, stop=False, start=False, dim=False, n=False, box=False, centre=None):
        """A small plan of the zig-zags: the kerb along the top, the road below."""
        fg = THEME["fg"]
        c.delete("all")
        if centre:
            for x in range(8, 222, 14):            # the centre line through the middle of them
                c.create_line(x, 23, x + 8, 23, fill=THEME["fg_dim"], width=1)
            c.create_line(8, 4, 222, 4, fill=THEME["fg_dim"], width=1)
            c.create_line(8, 46, 222, 46, fill=THEME["fg_dim"], width=1)
            c.create_text(115, 58, text="centre line", fill=THEME["accent"], font=("TkDefaultFont", 8))
        else:
            c.create_line(8, 12, 222, 12, fill=THEME["fg_dim"], width=1)
            if centre is False:
                c.create_text(115, 46, text="kerb at the top", fill=THEME["accent"], font=("TkDefaultFont", 8))
        x0, x1 = 22, 212
        if stop:
            c.create_line(16, 12, 16, 62, fill=fg, width=4)
        if start:
            c.create_line(x0 - 4, 16, x0 - 4, 30, fill=fg, width=4)
        k = 6
        step = (x1 - x0) / k
        flip = centre and self.flip.get()
        for i in range(k):
            ya, yb = (17, 29) if (i % 2 == 0) != bool(flip) else (29, 17)
            c.create_line(x0 + i * step + 2, ya, x0 + (i + 1) * step - 2, yb, fill=fg, width=2)
        c.create_line(x1 + 4, 16, x1 + 4, 30, fill=fg, width=4)
        if box:
            c.create_rectangle(x0 - 9, 8, x1 + 9, 36, outline=THEME["accent"], dash=(4, 3))
            c.create_text((x0 + x1) / 2, 50, text="one block", fill=THEME["accent"], font=("TkDefaultFont", 8))
        if dim:
            c.create_line(x0 - 4, 48, x1 + 4, 48, fill=THEME["accent"], width=1, arrow="both")
            c.create_text((x0 + x1) / 2, 58, text="start to end", fill=THEME["accent"], font=("TkDefaultFont", 8))
        if n:
            for i in range(k):
                c.create_text(x0 + (i + 0.5) * step, 44, text=str(i + 1), fill=THEME["accent"],
                              font=("TkDefaultFont", 8))

    def choose(self, key):
        if key[0] == "term":
            self.term = key[1]
        elif key[0] == "block":
            self.block = key[1]
        elif key[0] == "pos":
            self.pos = key[1]
        else:
            self.fit = key[1]
        self.show()

    def show(self):
        for key, (f, c, paint) in self.tiles.items():
            on = {"term": self.term, "fit": self.fit, "block": self.block, "pos": self.pos}[key[0]] == key[1]
            col = THEME["accent"] if on else THEME["bg"]
            f.configure(highlightbackground=col, highlightcolor=col)
            paint(c)

    def ok(self):
        r = (self.term, None if self.fit else int(self.marks.get()), self.pos,
             "Yes" if self.pos == "Centre" and self.flip.get() else "No")
        want = "Yes" if self.block else "No"
        try:
            if get_setting("ZigZagBlock", "No").strip().lower() != want.lower():
                write_settings({"ZigZagBlock": want})       # read by the crossings as well
        except OSError as e:
            messagebox.showwarning("Zig-Zags", "Could not save the block choice: %s" % e, parent=self)
        self.destroy()
        self.on_pick(r)


SP_VEHICLES = [("Car", "Car", (5.0, 1.9, 2.9, 0.9, 35.0)), ("Bus", "Bus", (12.0, 2.55, 5.9, 2.7, 37.0)),
               ("Refuse", "Refuse Vehicle", (10.0, 2.5, 4.9, 1.7, 28.0)), ("Rigid", "Rigid HGV", (10.0, 2.5, 6.0, 1.4, 34.0)),
               ("Artic", "Articulated HGV", (6.0, 2.55, 3.8, 1.35, 20.5, 0.6, 13.6, 1.6, 8.1))]
SP_SIZES = [("Length", "Length (m)"), ("Width", "Width (m)"), ("Wheelbase", "Wheelbase (m)"),
            ("FrontOverhang", "Front Overhang (m)"), ("Steering", "Steering Lock (degrees)")]
# the articulated HGV: the five above are its tractor unit, then the trailer
SP_TRAILER = [("FifthWheel", "Fifth Wheel Ahead of Rear Axle (m)"), ("TrailerLength", "Trailer Length (m)"),
              ("TrailerKingpin", "Kingpin Behind Trailer Front (m)"), ("TrailerAxle", "Kingpin to Trailer Axles (m)")]
SP_ARTIC_SIZES = [(k, ("Tractor " + t) if k in ("Length", "Wheelbase", "FrontOverhang") else t)
                  for k, t in SP_SIZES] + SP_TRAILER


def sp_sizes(name):
    """A vehicle's sizes from the settings: length, width, wheelbase, front overhang, lock,
    and for the articulated HGV the fifth wheel, trailer length, kingpin and trailer axles."""
    dflt = dict((n, d) for n, _t, d in SP_VEHICLES)[name]
    out = []
    for (key, _label), d in zip(SP_SIZES + SP_TRAILER, dflt):
        try:
            out.append(float(get_setting("SP%s%s" % (name, key), str(d))))
        except ValueError:
            out.append(d)
    return out


class SweptPathPicker(tk.Toplevel):
    """The options of Swept Path as pictures: the vehicle, the tracks, how often
    the outline is drawn and whether it all becomes one block."""

    def __init__(self, master, last, on_pick):
        super().__init__(master)
        self.title("Swept Path")
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        last = dict(last or {})
        self.v = {"vehicle": last.get("vehicle", "Bus"), "body": last.get("body", "Yes"),
                  "often": "ends" if last.get("ends") == "Yes" else
                           (last.get("every", 10) > 0 if "every" in last else True),
                  "block": get_setting("SweptPathBlock", "No").strip().lower() == "yes"}
        self.every = tk.IntVar(value=int(last.get("every") or 10))
        self.tiles = {}
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        vf = ttk.LabelFrame(self, text="Vehicle", padding=4)
        vf.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 2))
        for i, (name, title, _d) in enumerate(SP_VEHICLES):
            sz = sp_sizes(name)
            L, W, wb, fo, lock = sz[:5]
            if len(sz) > 5:                          # the whole length of an articulated vehicle
                L = fo + wb - sz[5] + sz[6] - sz[7]
            try:
                rad = "tightest turn %.1f m" % (wb / math.sin(math.radians(lock)))
            except (ValueError, ZeroDivisionError):
                rad = "check its sizes in Settings"
            self.tile(vf, i, ("vehicle", name), title, "%g m long, %s" % (L, rad),
                      lambda c, n=name: self.p_vehicle(c, n))
        tf = ttk.LabelFrame(self, text="Tracks", padding=4)
        tf.grid(row=1, column=0, sticky="ew", padx=6, pady=2)
        self.tile(tf, 0, ("body", "No"), "Wheels only", "The outside of the tyres",
                  lambda c: self.p_tracks(c, False), wide=True)
        self.tile(tf, 1, ("body", "Yes"), "Wheels and body", "And the corners of the body, broken",
                  lambda c: self.p_tracks(c, True), wide=True)
        of = ttk.LabelFrame(self, text="Vehicle outlines", padding=4)
        of.grid(row=2, column=0, sticky="ew", padx=6, pady=2)
        self.tile(of, 0, ("often", "ends"), "Start and end only", "Where it sets off and where it stops",
                  lambda c: self.p_outlines(c, "ends"))
        self.tile(of, 1, ("often", False), "At the clicks", "At the start and each point picked",
                  lambda c: self.p_outlines(c, False))
        f = self.tile(of, 2, ("often", True), "And at a spacing", "Also every so many metres driven",
                      lambda c: self.p_outlines(c, True))
        row = ttk.Frame(f)
        row.pack(pady=(0, 4))
        sp = ttk.Spinbox(row, from_=2, to=50, width=4, textvariable=self.every, state="readonly",
                         command=lambda: self.choose(("often", True)))
        sp.pack(side="left")
        sp.bind("<Button-1>", lambda e: self.choose(("often", True)), add="+")
        ttk.Label(row, text=" m").pack(side="left")
        bf = ttk.LabelFrame(self, text="Draw as", padding=4)
        bf.grid(row=3, column=0, sticky="ew", padx=6, pady=2)
        self.tile(bf, 0, ("block", False), "Separate lines", "Each track and outline on its own",
                  lambda c: self.p_tracks(c, True), wide=True)
        self.tile(bf, 1, ("block", True), "One block", "The whole swept path together",
                  lambda c: self.p_tracks(c, True, box=True), wide=True)
        ttk.Label(self, text="Then pick the middle of the front axle at the start and the way the vehicle faces, and click\n"
                             "the points it drives through. Circles show its tightest turns: it cannot reach inside them.\n"
                             "Type U to undo the last point, S to drive a distance straight on; Enter or Esc to finish.",
                  style="Hint.TLabel").grid(row=4, column=0, padx=8, pady=4, sticky="w")
        self.msg = ttk.Label(self, text="", foreground="#c0392b")
        self.msg.grid(row=5, column=0, padx=8, sticky="w")
        b = ttk.Frame(self)
        b.grid(row=6, column=0, pady=6)
        ttk.Button(b, text="Draw", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.show()
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.show()
        self.focus_force()

    def tile(self, parent, col, key, title, hint, paint, wide=False):
        f = tk.Frame(parent, highlightthickness=3, cursor="hand2")
        f.grid(row=0, column=col, columnspan=1, padx=4, pady=2, sticky="n")
        c = tk.Canvas(f, width=300 if wide else 145, height=62, highlightthickness=0, cursor="hand2")
        c.pack(padx=2, pady=2)
        lb = tk.Label(f, text=title, font=("TkDefaultFont", 10, "bold"))
        lb.pack()
        hl = tk.Label(f, text=hint, font=("TkDefaultFont", 8))
        hl.pack(pady=(0, 2))
        for w in (f, c, lb, hl):
            w.bind("<Button-1>", lambda e: self.choose(key))
            w.bind("<Double-Button-1>", lambda e: (self.choose(key), self.ok()))
        self.tiles[key] = (f, c, paint)
        return f

    def choose(self, key):
        self.v[key[0]] = key[1]
        self.show()

    def show(self):
        for key, (f, c, paint) in self.tiles.items():
            col = THEME["accent"] if self.v[key[0]] == key[1] else THEME["bg"]
            f.configure(highlightbackground=col, highlightcolor=col)
            c.delete("all")
            paint(c)

    def outline(self, c, x, y, a, name, k, col, wheels=True):
        """A vehicle in plan, front axle middle at (x, y), heading a (radians, y down), k px per m."""
        sz = sp_sizes(name)
        L, W, wb, fo, _lock = sz[:5]
        ux, uy, nx, ny = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
        def at(along, side):
            return x + (along * ux + side * nx) * k, y + (along * uy + side * ny) * k
        ro = L - wb - fo
        body = [at(fo, -W / 2), at(fo, W / 2), at(-wb - ro, W / 2), at(-wb - ro, -W / 2)]
        c.create_polygon([q for p in body for q in p], outline=col, fill="", width=1)
        if wheels:
            for along in (0, -wb):
                for side in (-W / 2 + 0.15, W / 2 - 0.15):
                    p0, p1 = at(along + 0.45, side), at(along - 0.45, side)
                    c.create_line(*p0, *p1, fill=col, width=3)
        tip = at(fo, 0)
        c.create_line(*at(fo - min(1.5, 0.15 * L), -W / 2), *tip, *at(fo - min(1.5, 0.15 * L), W / 2), fill=col)
        if len(sz) > 5:                              # the semi-trailer, straight behind
            fw, tl, tk, ta = sz[5:9]
            front = -wb + fw + tk
            body = [at(front, -W / 2), at(front, W / 2), at(front - tl, W / 2), at(front - tl, -W / 2)]
            c.create_polygon([q for p in body for q in p], outline=col, fill="", width=1)
            if wheels:
                for d in (-1.3, 0.0, 1.3):          # a group of three axles
                    for side in (-W / 2 + 0.15, W / 2 - 0.15):
                        p0, p1 = at(-wb + fw - ta + d + 0.45, side), at(-wb + fw - ta + d - 0.45, side)
                        c.create_line(*p0, *p1, fill=col, width=3)

    def p_vehicle(self, c, name):
        sz = sp_sizes(name)
        L, W, wb, fo, _lock = sz[:5]
        if len(sz) > 5:
            L = fo + wb - sz[5] + sz[6] - sz[7]
        k = 8.0                                    # the same scale for all: 8 px a metre
        self.outline(c, 72 + (L / 2 - fo) * k, 26, 0.0, name, k, THEME["fg"])
        c.create_line(72 - L / 2 * k, 50, 72 + L / 2 * k, 50, fill=THEME["accent"], arrow="both")

    def p_tracks(self, c, body, box=False):
        """A quarter turn to the left: the wheel tracks, and the body corners broken."""
        fg = THEME["fg"]
        cx, cy = 150, 66
        for r, dash, w in ((44, None, 2), (30, None, 2)) + (((50, (4, 3), 1), (24, (4, 3), 1)) if body else ()):
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-90, style="arc", outline=fg, width=w,
                         dash=dash)
            c.create_line(cx - 130, cy - r, cx, cy - r, fill=fg, width=w, dash=dash)
        if box:
            c.create_rectangle(14, 10, 200, 62, outline=THEME["accent"], dash=(4, 3))
            c.create_text(250, 30, text="one block", fill=THEME["accent"], font=("TkDefaultFont", 8))

    def p_outlines(self, c, often):
        """A path of three clicks (circles) on a small canvas: the outlines where
        each choice draws them."""
        fg = THEME["fg"]
        clicks = (22, 72, 124)
        xs = {"ends": (22, 124), False: clicks, True: (22, 47, 72, 98, 124)}[often]
        c.create_line(10, 31, 136, 31, fill=THEME["fg_dim"], dash=(4, 3))
        for x in xs:
            self.outline(c, x, 31, 0.0, "Car", 3.6, fg, wheels=False)
        for x in clicks:
            c.create_oval(x - 3, 28, x + 3, 34, outline=THEME["accent"], width=2)
        if often is True:
            c.create_line(72, 52, 98, 52, fill=THEME["accent"], arrow="both")
            c.create_text(85, 60, text="%d m" % self.every.get(), fill=THEME["accent"], font=("TkDefaultFont", 8),
                          anchor="s")

    def ok(self):
        sz = sp_sizes(self.v["vehicle"])
        L, W, wb, fo, lock = sz[:5]
        trailer_ok = len(sz) == 5 or (sz[8] > 0 and sz[7] >= 0 and sz[7] + sz[8] <= sz[6])
        if not (wb > 0 and 0 < lock < 80 and L - wb - fo >= 0 and W > 0 and trailer_ok):
            self.msg.configure(text="The %s sizes in Settings are not possible: check them on the Swept Paths page."
                               % self.v["vehicle"])
            return
        r = {"vehicle": self.v["vehicle"], "body": self.v["body"],
             "every": int(self.every.get()) if self.v["often"] is True else 0,
             "ends": "Yes" if self.v["often"] == "ends" else "No"}
        want = "Yes" if self.v["block"] else "No"
        try:
            if get_setting("SweptPathBlock", "No").strip().lower() != want.lower():
                write_settings({"SweptPathBlock": want})
        except OSError as e:
            messagebox.showwarning("Swept Path", "Could not save the block choice: %s" % e, parent=self)
        self.destroy()
        self.on_pick(r)


CR_LIMITS = {"Pedestrian": (2.4, 10.0), "Toucan": (3.0, 10.0), "Equestrian": (2.4, 10.0), "Gap": (3.0, 5.0),
             "Zebra": (2.4, 10.0)}
CR_WIDTH = {"Pedestrian": 2.4, "Toucan": 4.0, "Equestrian": 3.0, "Zebra": 2.4}


class CrossingPicker(tk.Toplevel):
    """The options of Signal Crossing (mode "signal"), Complete Crossing ("full") or
    Zebra Crossing ("zebra") as pictures, with the sizes beside them. on_pick gets
    a dict of the answers."""
    TW, TH = 150, 56

    def __init__(self, master, mode, last, on_pick):
        super().__init__(master)
        self.zebra = zebra = mode == "zebra"
        self.full = full = mode in ("full", "zebra")
        self.title({"signal": "Signal Crossing", "full": "Complete Crossing", "zebra": "Zebra Crossing"}[mode])
        self.transient(master)
        self.resizable(False, False)
        self.on_pick = on_pick
        last = dict(last or {})
        self.v = {"kind": "Zebra" if zebra else last.get("kind", "Pedestrian"), "k2": last.get("k2", "Toucan"),
                  "sl": last.get("sl", "Two-way"), "tk": last.get("tk", "L-shape"),
                  "dk": last.get("dk", "Yes"), "dm": last.get("dm", "Yes"),
                  "block": get_setting("ZigZagBlock", "No").strip().lower() == "yes"}
        if full and self.v["sl"] == "None":
            self.v["sl"] = "Two-way"
        self.tiles = {}
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        left, right = ttk.Frame(self), ttk.Frame(self)
        left.grid(row=0, column=0, sticky="n", padx=(6, 2), pady=6)
        right.grid(row=0, column=1, sticky="n", padx=(2, 6), pady=6)

        if not zebra:          # a zebra has no kind to choose
            f = self.group(left, "Crossing")
            for i, (k, t, h) in enumerate([("Pedestrian", "Pedestrian (Puffin)", "Walkers only"),
                                           ("Toucan", "Toucan", "Walkers and cyclists"),
                                           ("Equestrian", "Equestrian", "Horse riders"),
                                           ("Parallel", "Parallel (Pegasus)", "Equestrian beside another")]):
                self.tile(f, i // 2, i % 2, ("kind", k), t, h, lambda c, k=k: self.p_kind(c, k))
            f = self.group(left, "Beside the equestrian crossing")
            self.tile(f, 0, 0, ("k2", "Toucan"), "Toucan", "", lambda c: self.p_kind(c, "Toucan"),
                      on=lambda: self.v["kind"] == "Parallel")
            self.tile(f, 0, 1, ("k2", "Pedestrian"), "Pedestrian", "", lambda c: self.p_kind(c, "Pedestrian"),
                      on=lambda: self.v["kind"] == "Parallel")
        f = self.group(left, "Widths")
        self.width_kind = None
        self.e = {}
        rows = [("w1", "Crossing width (m)")] + ([] if zebra else [("gap", "Gap between them (m)"),
                                                                   ("w2", "Equestrian width (m)")])
        for r, (key, label) in enumerate(rows):
            lab = ttk.Label(f, text=label, width=22)
            lab.grid(row=r, column=0, sticky="w", padx=4, pady=2)
            if key == "w1":
                self.w1_label = lab
            var = tk.StringVar(value=str(last.get(key, {"w1": CR_WIDTH.get(self.v["kind"], 2.4), "gap": 3.0,
                                                        "w2": 3.0}[key])))
            en = ttk.Entry(f, textvariable=var, width=7)
            en.grid(row=r, column=1, padx=4, pady=2)
            hint = ttk.Label(f, text="", style="Hint.TLabel")
            hint.grid(row=r, column=2, sticky="w", padx=4)
            self.e[key] = (var, en, hint)
        self.width_kind = self.v["kind"]

        f = self.group(left if zebra else right, "Road and give way lines" if zebra else "Road and stop lines")
        roads = [("Two-way", "Two-way road", "Give way lines to the centre line" if zebra else "Stop lines to the centre line"),
                 ("One-way", "One-way road", "Give way line on the approach" if zebra else "Stop line on the approach")]
        if not full:
            roads.append(("None", "No stop lines", "Studs and widths only"))
        for i, (k, t, h) in enumerate(roads):
            self.tile(f, 0, i, ("sl", k), t, h, lambda c, k=k: self.p_road(c, k))
        g = ttk.Frame(f)
        g.grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Label(g, text="Give way lines to the stripes (m)" if zebra else "Stop lines to the studs (m)").pack(
            side="left", padx=4, pady=2)
        self.ds = tk.StringVar(value=str(last.get("ds", 1.1 if zebra else 3.0)))
        self.ds_entry = ttk.Entry(g, textvariable=self.ds, width=7)
        self.ds_entry.pack(side="left", padx=4)
        ttk.Label(g, text="1.1 to 10, normally 1.1 to 3" if zebra else "1.7 to 10, normally 3",
                  style="Hint.TLabel").pack(side="left", padx=4)
        if full:
            f = self.group(right, "Zig-zags")
            self.tile(f, 0, 0, ("block", False), "Separate lines", "Each mark on its own", lambda c: self.p_zig(c, False))
            self.tile(f, 0, 1, ("block", True), "One block", "One for each side", lambda c: self.p_zig(c, True))
            g = ttk.Frame(f)
            g.grid(row=1, column=0, columnspan=3, sticky="w")
            ttk.Label(g, text="Marks on each side").pack(side="left", padx=4, pady=2)
            try:
                m = int(float(get_setting("ZigZagMarks", "8")))
            except ValueError:
                m = 8
            self.marks = tk.IntVar(value=int(last.get("n", m if 2 <= m <= 18 else 8)))
            ttk.Spinbox(g, from_=2, to=18, width=4, textvariable=self.marks, state="readonly").pack(side="left", padx=4)
            ttk.Label(g, text="2 to 18, 8 is standard", style="Hint.TLabel").pack(side="left", padx=4)
            f = self.group(right, "Blister paving at both kerbs")
            for i, (k, t) in enumerate([("L-shape", "L shape"), ("Two-rows", "Two rows"),
                                        ("Three-rows", "Three rows"), ("None", "None")]):
                self.tile(f, 0, i, ("tk", k), t, "", lambda c, k=k: self.p_paving(c, k),
                          on=lambda: self.v["kind"] != "Equestrian", small=True)
            g = ttk.Frame(f)
            g.grid(row=1, column=0, columnspan=4, sticky="w")
            ttk.Label(g, text="Kerb to the back of the footway (m)").pack(side="left", padx=4, pady=2)
            try:
                fw = float(get_setting("FootwayWidth", "2"))
            except ValueError:
                fw = 2.0
            self.rear = tk.StringVar(value=str(last.get("rear", fw if fw >= 1 else 2.0)))
            self.rear_entry = ttk.Entry(g, textvariable=self.rear, width=7)
            self.rear_entry.pack(side="left", padx=4)
            ttk.Label(g, text="for the stem of the L", style="Hint.TLabel").pack(side="left", padx=4)
        f = self.group(right, "Kerbs and dimensions")
        col = 0
        if full:
            self.tile(f, 0, 0, ("dk", "Yes"), "Dropped kerbs", "", lambda c: self.p_kerb(c, True), small=True)
            self.tile(f, 0, 1, ("dk", "No"), "No dropped kerbs", "", lambda c: self.p_kerb(c, False), small=True)
            col = 2
        self.tile(f, 0, col, ("dm", "Yes"), "Dimensions", "", lambda c: self.p_dim(c, True), small=True)
        self.tile(f, 0, col + 1, ("dm", "No"), "No dimensions", "", lambda c: self.p_dim(c, False), small=True)

        self.msg = ttk.Label(self, text="", foreground="#d03030")
        self.msg.grid(row=1, column=0, columnspan=2, sticky="w", padx=8)
        ttk.Label(self, text="Then select the kerb at each side for the markings to follow (or press Enter for straight "
                             "kerbs).\nPick one edge of the crossing at one kerb, the same edge at the other kerb and the side "
                             "the crossing is on;\nthen the centre line of a two-way road, or a point on the approach of a "
                             "one-way road.", style="Hint.TLabel").grid(row=2, column=0, columnspan=2, sticky="w", padx=8)
        b = ttk.Frame(self)
        b.grid(row=3, column=0, columnspan=2, pady=6)
        ttk.Button(b, text="Draw", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        theme_tk(self)
        self.show()
        self.update_idletasks()
        x = min(master.winfo_pointerx() - 40, self.winfo_screenwidth() - self.winfo_reqwidth() - 10)
        self.geometry("+%d+%d" % (max(0, x), master.winfo_pointery() + 10))
        self.focus_force()

    def group(self, parent, title):
        f = ttk.LabelFrame(parent, text=title, padding=3)
        f.pack(fill="x", pady=2)
        return f

    def tile(self, parent, row, col, key, title, hint, paint, on=None, small=False):
        f = tk.Frame(parent, highlightthickness=3, cursor="hand2")
        f.grid(row=row, column=col, padx=2, pady=2, sticky="n")
        c = tk.Canvas(f, width=110 if small else self.TW, height=46 if small else self.TH,
                      highlightthickness=0, cursor="hand2")
        c.pack(padx=2, pady=2)
        lb = tk.Label(f, text=title, font=("TkDefaultFont", 9, "bold"))
        lb.pack()
        ws = [f, c, lb]
        if hint:
            hl = tk.Label(f, text=hint, font=("TkDefaultFont", 8))
            hl.pack(pady=(0, 2))
            ws.append(hl)
        for w in ws:
            w.bind("<Button-1>", lambda e: self.choose(key))
            w.bind("<Double-Button-1>", lambda e: (self.choose(key), self.ok()))
        self.tiles[key] = (f, c, paint, on, ws[2:])

    def enabled(self, key):
        on = self.tiles[key][3]
        return on is None or on()

    def choose(self, key):
        if not self.enabled(key):
            return
        self.v[key[0]] = key[1]
        if key[0] == "kind" and self.width_kind:
            var = self.e["w1"][0]
            try:
                same = abs(float(var.get()) - CR_WIDTH.get(self.width_kind, 2.4)) < 1e-6
            except ValueError:
                same = True
            k = self.v["k2"] if key[1] == "Parallel" else key[1]
            if same:                       # not changed by hand: follow the kind
                var.set(str(CR_WIDTH.get(k, 2.4)))
            self.width_kind = k
        if key[0] == "k2" and self.v["kind"] == "Parallel":
            self.choose(("kind", "Parallel"))
            return
        self.show()

    def show(self):
        t = THEME
        for key, (f, c, paint, on, labels) in self.tiles.items():
            en = self.enabled(key)
            sel = en and self.v.get(key[0]) == key[1]
            col = t["accent"] if sel else t["bg"]
            f.configure(highlightbackground=col, highlightcolor=col, cursor="hand2" if en else "arrow")
            c.configure(cursor="hand2" if en else "arrow")
            for w in labels:
                w.configure(foreground=t["fg"] if en else t["fg_dim"])
            self.fg = t["fg"] if en else t["fg_dim"]
            c.delete("all")
            paint(c)
        par = self.v["kind"] == "Parallel"
        k = self.v["k2"] if par else self.v["kind"]
        lims = {"w1": CR_LIMITS[k], "gap": CR_LIMITS["Gap"], "w2": CR_LIMITS["Equestrian"]}
        self.w1_label.configure(text="%s width (m)" % k)
        lims["w1"] = CR_LIMITS[k]
        for key, (var, en, hint) in self.e.items():
            use = key == "w1" or par
            en.configure(state="normal" if use else "disabled")
            lo, hi = lims[key]
            rec = ", 4 is recommended" if key == "w1" and k == "Toucan" else ""
            hint.configure(text="%g to %g%s" % (lo, hi, rec) if use else "")
        self.ds_entry.configure(state="disabled" if self.v["sl"] == "None" else "normal")
        if self.full:
            self.rear_entry.configure(state="normal" if self.v["kind"] != "Equestrian" and self.v["tk"] == "L-shape"
                                      else "disabled")

    # ---- pictures: the road runs across, the kerbs at the top and bottom ----
    def road(self, c, w, h):
        dim = self.fg
        c.create_line(4, 6, w - 4, 6, fill=dim)
        c.create_line(4, h - 6, w - 4, h - 6, fill=dim)

    def studs(self, c, x, h):
        for y in range(10, h - 8, 6):
            c.create_rectangle(x - 1, y, x + 1, y + 2, fill=self.fg, outline=self.fg)

    def person(self, c, x, y):
        fg = self.fg
        c.create_oval(x - 3, y - 13, x + 3, y - 7, outline=fg, width=2)
        c.create_line(x, y - 7, x, y + 3, fill=fg, width=2)
        c.create_line(x - 5, y - 3, x + 5, y - 3, fill=fg, width=2)
        c.create_line(x, y + 3, x - 4, y + 11, fill=fg, width=2)
        c.create_line(x, y + 3, x + 4, y + 11, fill=fg, width=2)

    def bike(self, c, x, y):
        fg = self.fg
        for dx in (-7, 7):
            c.create_oval(x + dx - 5, y + 1, x + dx + 5, y + 11, outline=fg, width=2)
        c.create_line(x - 7, y + 6, x - 1, y - 2, x + 7, y + 6, fill=fg, width=2)
        c.create_line(x - 1, y - 2, x + 5, y - 2, fill=fg, width=2)

    def horseshoe(self, c, x, y):
        c.create_arc(x - 9, y - 10, x + 9, y + 14, start=-40, extent=260, style="arc", outline=self.fg, width=4)

    def p_kind(self, c, k):
        w, h = int(c["width"]), int(c["height"])
        self.road(c, w, h)
        m = h // 2
        if k == "Parallel":
            for x in (30, 62, 88, 120):
                self.studs(c, x, h)
            self.person(c, 46, m)
            self.horseshoe(c, 104, m - 2)
            return
        for x in (w // 2 - 30, w // 2 + 30):
            self.studs(c, x, h)
        if k == "Pedestrian":
            self.person(c, w // 2, m)
        elif k == "Toucan":
            self.person(c, w // 2 - 12, m)
            self.bike(c, w // 2 + 12, m - 4)
        else:
            self.horseshoe(c, w // 2, m - 2)

    def p_road(self, c, k):
        w, h = int(c["width"]), int(c["height"])
        fg = self.fg
        self.road(c, w, h)
        cx = w // 2
        if self.zebra:
            for y in range(9, h - 8, 8):              # the white stripes
                c.create_rectangle(cx - 8, y, cx + 8, y + 4, fill=fg, outline=fg)
        else:
            for x in (cx - 10, cx + 10):
                self.studs(c, x, h)
        if k == "Two-way":
            for x in list(range(6, cx - 30, 12)) + list(range(cx + 30, w - 8, 12)):
                c.create_line(x, h // 2, x + 6, h // 2, fill=fg)
            # traffic keeps left: going right along the top, left along the bottom
            self.stop(c, cx - 22, 8, h // 2)
            self.stop(c, cx + 22, h // 2, h - 8)
            c.create_line(14, 15, 40, 15, fill=THEME["accent"], arrow="last")
            c.create_line(w - 14, h - 15, w - 40, h - 15, fill=THEME["accent"], arrow="last")
        elif k == "One-way":
            self.stop(c, cx - 22, 8, h - 8)
            for y in (18, h - 18):
                c.create_line(14, y, 40, y, fill=THEME["accent"], arrow="last")

    def stop(self, c, x, y0, y1):
        """A stop line, or the broken give way line of a zebra."""
        if self.zebra:
            for y in range(y0, y1 - 2, 6):
                c.create_line(x, y, x, min(y + 3, y1), fill=self.fg, width=3)
        else:
            c.create_line(x, y0, x, y1, fill=self.fg, width=3)

    def p_zig(self, c, block):
        w, h = int(c["width"]), int(c["height"])
        fg = self.fg
        c.create_line(4, 6, w - 4, 6, fill=fg)
        x0, x1, k = 16, w - 16, 5
        st = (x1 - x0) / k
        for i in range(k):
            ya, yb = (10, 20) if i % 2 == 0 else (20, 10)
            c.create_line(x0 + i * st + 2, ya, x0 + (i + 1) * st - 2, yb, fill=fg, width=2)
        c.create_line(x1 + 4, 9, x1 + 4, 21, fill=fg, width=4)
        if block:
            c.create_rectangle(x0 - 6, 4, x1 + 9, 26, outline=THEME["accent"], dash=(4, 3))
            c.create_text(w // 2, 40, text="one block", fill=THEME["accent"], font=("TkDefaultFont", 8))

    def p_paving(self, c, k):
        w, h = int(c["width"]), int(c["height"])
        fg = self.fg
        red = "#d03030" if fg == THEME["fg"] else fg
        ky = h - 12
        c.create_line(4, ky, w - 4, ky, fill=fg)
        if k == "None":
            c.create_text(w // 2, ky - 16, text="none", fill=fg, font=("TkDefaultFont", 8))
            return
        rows = {"L-shape": 2, "Two-rows": 2, "Three-rows": 3}[k]
        s = 7
        x0 = w // 2 - 3 * s
        for r in range(rows):
            for i in range(6):
                c.create_rectangle(x0 + i * s, ky - (r + 1) * s - 1, x0 + (i + 1) * s - 2, ky - r * s - 3, outline=red)
        if k == "L-shape":
            for r in range(rows, 5):
                for i in range(3):
                    c.create_rectangle(x0 + (i + 3) * s, ky - (r + 1) * s - 1, x0 + (i + 4) * s - 2, ky - r * s - 3,
                                       outline=red)

    def p_kerb(self, c, dropped):
        w, h = int(c["width"]), int(c["height"])
        fg = self.fg
        org = "#e07c04" if fg == THEME["fg"] else fg
        ky = h - 14
        if dropped:
            # the kerb seen from the road: full height at the ends, lowered between the droppers
            c.create_line(4, ky - 8, 28, ky - 8, fill=fg, width=2)
            c.create_line(w - 28, ky - 8, w - 4, ky - 8, fill=fg, width=2)
            c.create_line(28, ky - 8, 40, ky, w - 40, ky, w - 28, ky - 8, fill=org, width=3)
            c.create_line(4, ky + 4, w - 4, ky + 4, fill=fg)
        else:
            c.create_line(4, ky, w - 4, ky, fill=fg, width=2)

    def p_dim(self, c, dim):
        w, h = int(c["width"]), int(c["height"])
        fg = self.fg
        for y in (12, h - 12):
            for x in range(14, w - 30, 6):
                c.create_rectangle(x, y - 1, x + 2, y + 1, fill=fg, outline=fg)
        if dim:
            ac = THEME["accent"] if fg == THEME["fg"] else fg
            c.create_line(w - 18, 12, w - 18, h - 12, fill=ac, arrow="both")
            c.create_text(w - 42, h // 2, text="2.4", fill=ac, font=("TkDefaultFont", 10, "bold"))

    def number(self, text, lo, hi, what):
        try:
            v = float(text)
        except ValueError:
            raise ValueError("%s must be a number." % what)
        if v < lo - 1e-9 or (hi is not None and v > hi + 1e-9):
            raise ValueError("%s must be %g to %g m." % (what, lo, hi) if hi is not None else
                             "%s must be at least %g m." % (what, lo))
        return v

    def ok(self):
        v = self.v
        par = v["kind"] == "Parallel"
        k = v["k2"] if par else v["kind"]
        r = {"sl": v["sl"], "dm": v["dm"]} if self.zebra else {"kind": v["kind"], "sl": v["sl"], "dm": v["dm"]}
        try:
            r["w1"] = self.number(self.e["w1"][0].get(), *CR_LIMITS[k], what="The %s width" % k.lower())
            if par:
                r["k2"] = v["k2"]
                r["gap"] = self.number(self.e["gap"][0].get(), *CR_LIMITS["Gap"], what="The gap")
                r["w2"] = self.number(self.e["w2"][0].get(), *CR_LIMITS["Equestrian"], what="The equestrian width")
            if v["sl"] != "None":
                r["ds"] = self.number(self.ds.get(), *((1.1, 10.0) if self.zebra else (1.7, 10.0)),
                                      what="Give way lines to the stripes" if self.zebra else "Stop lines to the studs")
            if self.full:
                r["n"] = int(self.marks.get())
                r["dk"] = v["dk"]
                if v["kind"] != "Equestrian":
                    r["tk"] = v["tk"]
                    if v["tk"] == "L-shape":
                        r["rear"] = self.number(self.rear.get(), 1.0, None, what="The footway width")
        except ValueError as e:
            self.msg.configure(text=str(e))
            return
        if self.full:
            want = "Yes" if v["block"] else "No"
            try:
                if get_setting("ZigZagBlock", "No").strip().lower() != want.lower():
                    write_settings({"ZigZagBlock": want})
            except OSError as e:
                messagebox.showwarning(self.title(), "Could not save the block choice: %s" % e, parent=self)
        self.destroy()
        self.on_pick(r)


def lisp_alist(d):
    """A dict as a Lisp association list of strings and numbers."""
    return "(list %s)" % " ".join("(cons %s %s)" % (lisp_str(k), lisp_str(v) if isinstance(v, str) else repr(v))
                                  for k, v in d.items())


# title block entries in the drawing frames (Frames/MS Frame <size>.dwg)
TITLE_FIELDS = [("COMPANY", "Company"), ("CLIENT", "Client"), ("PROJECT", "Project"),
                ("TITLE1", "Drawing title"), ("TITLE2", "Title, 2nd line"), ("DRAWN", "Drawn"),
                ("CHECKED", "Checked"), ("APPROVED", "Approved"), ("DWGNO", "Drawing No."), ("REV", "Rev")]
FRAME_ONLY_FIELDS = [("SCALE", "Scale"), ("SIZE", "Size"), ("DATE", "Date")]   # set by the layout button
SHEETS = [("A4", "297 x 210"), ("A3", "420 x 297"), ("A2", "594 x 420"), ("A1", "841 x 594"),
          ("A0", "1189 x 841")]
PORTRAIT_SHEETS = [("A4P", "210 x 297"), ("A3P", "297 x 420"), ("A2P", "420 x 594"), ("A1P", "594 x 841"),
                   ("A0P", "841 x 1189")]


def frame_file(size):
    """The frame drawing's name for a size: A3 -> MS Frame A3, A3P -> MS Frame A3 Portrait."""
    return "MS Frame " + (size[:-1] + " Portrait" if size.endswith("P") else size)


class TitleBlockDialog(tk.Toplevel):
    """The drawing template window (sheet size and title block entries), and the
    title block editor for a frame already on a layout (entries only)."""

    def __init__(self, master, title, values, on_ok, ok_text, size=None, fields=TITLE_FIELDS, on_edit_frame=None,
                 on_edit_existing=None):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.on_ok = on_ok
        self.on_edit_frame = on_edit_frame
        self.size = size
        self.size_buttons = {}
        self.vars = {}
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        row = 0
        if size:
            lf = ttk.LabelFrame(self, text="Drawing size (mm)", padding=4)
            lf.grid(row=row, column=0, sticky="ew", padx=8, pady=(8, 4))
            for r, (sheets, word) in enumerate(((SHEETS, "Landscape"), (PORTRAIT_SHEETS, "Portrait"))):
                ttk.Label(lf, text=word).grid(row=r, column=0, sticky="w", padx=(2, 6))
                for i, (name, dims) in enumerate(sheets, 1):
                    b = tk.Button(lf, text="%s\n%s" % (name.rstrip("P"), dims), width=10, pady=4,
                                  command=lambda n=name: self.select(n))
                    b.bind("<Double-Button-1>", lambda e, n=name: (self.select(n), self.ok()))
                    b.grid(row=r, column=i, padx=2, pady=2)
                    self.size_buttons[name] = b
            if on_edit_frame:
                ttk.Button(lf, text="Edit frame\ndesign...", command=self.edit_frame).grid(
                    row=0, column=len(SHEETS) + 1, rowspan=2, padx=(10, 2), pady=2, sticky="ns")
            row += 1
        lf = ttk.LabelFrame(self, text="Title block", padding=6)
        lf.grid(row=row, column=0, sticky="ew", padx=8, pady=4)
        # project details down the left, sign-off details down the right
        left = [f for f in fields if f[0] in ("COMPANY", "CLIENT", "PROJECT", "TITLE1", "TITLE2", "SCALE", "DATE")]
        right = [f for f in fields if f not in left]
        placed = [(f, i, 0) for i, f in enumerate(left)] + [(f, i, 2) for i, f in enumerate(right)]
        for i, ((tag, label), r, c) in enumerate(placed):
            v = tk.StringVar(value=values.get(tag, ""))
            self.vars[tag] = v
            ttk.Label(lf, text=label).grid(row=r, column=c, sticky="e", padx=(6, 2), pady=2)
            e = ttk.Entry(lf, textvariable=v, width=30)
            e.grid(row=r, column=c + 1, sticky="w", padx=(2, 6), pady=2)
            if i == 0:
                first = e
        if size:
            ttk.Label(lf, text="Scale, size and date are filled in for you.", style="Hint.TLabel").grid(
                row=max(len(left), len(right)) + 1, column=0, columnspan=3, pady=(4, 0), sticky="w", padx=6)
        if on_edit_existing:
            ttk.Button(lf, text="Edit the title block already on a layout...",
                       command=lambda: (self.destroy(), on_edit_existing())).grid(
                row=max(len(left), len(right)) + 1, column=2, columnspan=2, pady=(6, 0), sticky="e", padx=6)
        f = ttk.Frame(self)
        f.grid(row=row + 1, column=0, pady=8)
        ttk.Button(f, text=ok_text, command=self.ok).pack(side="left", padx=4)
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        if size:
            self.select(size)
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.focus_force()
        first.focus_set()

    def select(self, name):
        self.size = name
        for n, b in self.size_buttons.items():
            b.ms_selected = n == name
            b.configure(relief="sunken" if n == name else "raised")
            theme_tk(b)

    def edit_frame(self):
        size = self.size
        self.destroy()
        self.on_edit_frame(size)

    def ok(self):
        values = {k: v.get().strip() for k, v in self.vars.items()}
        size = self.size
        self.destroy()
        self.on_ok(size, values)


UNIT_NAMES = {0: "not set", 1: "inches", 2: "feet", 3: "miles", 4: "millimetres", 5: "centimetres",
              6: "metres", 7: "kilometres", 8: "microinches", 9: "mils", 10: "yards"}
METRIC_UNITS = (4, 5, 6)        # INSUNITS values that are left alone


class UnitsDialog(tk.Toplevel):
    """The open drawing's units are not set, or are not metric: buttons to set them.
    It stays until it is answered, the units are set in CADCraft or another drawing
    is shown, and does not take the keyboard from CADCraft."""

    def __init__(self, master, drawing, title, units, entities, on_pick):
        super().__init__(master)
        self.withdraw()
        self.drawing, self.units, self.on_pick = drawing, units, on_pick
        self.title("Drawing Units")
        self.transient(master)
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", lambda: self.pick(None))
        self.bind("<Escape>", lambda e: self.pick(None))
        name = UNIT_NAMES.get(units, "not metric")
        head = ("The units of %s are not set." if units == 0 else "The units of %s are " + name + ".") % title
        ttk.Label(self, text=head, wraplength=460, justify="left").pack(anchor="w", padx=12, pady=(10, 4))
        text = "Mini Signals sizes everything from the drawing units. Which is this drawing in?"
        if entities:
            text += "\nWhat is already drawn keeps its size in units; it is not scaled."
        ttk.Label(self, text=text, style="Hint.TLabel", wraplength=460, justify="left").pack(anchor="w", padx=12)
        f = ttk.Frame(self)
        f.pack(padx=12, pady=10)
        for label, value in (("Metres", 6), ("Millimetres", 4), ("Leave as it is", None)):
            ttk.Button(f, text=label, command=lambda v=value: self.pick(v)).pack(side="left", padx=4)
        theme_tk(self)
        self.update_idletasks()
        x = max(0, master.winfo_rootx() + (master.winfo_width() - self.winfo_reqwidth()) // 2)
        y = master.winfo_rooty() + master.winfo_height() + 8
        if y + self.winfo_reqheight() > self.winfo_screenheight():
            y = max(0, master.winfo_rooty() - self.winfo_reqheight() - 40)
        self.geometry("+%d+%d" % (x, y))
        self.deiconify()

    def pick(self, units):
        self.destroy()
        self.on_pick(self.drawing, units)


class FramePicker(tk.Toplevel):
    """Choose which layout's drawing frame to edit."""

    def __init__(self, master, frames, on_pick):
        super().__init__(master)
        self.title("Edit Title Block")
        self.transient(master)
        self.bind("<Escape>", lambda e: self.destroy())
        ttk.Label(self, text="Which layout's title block?").pack(padx=10, pady=(8, 4))
        for f in frames:
            ttk.Button(self, text="%s   (%s)" % (f[2], f[1].replace("MS Frame ", "")), width=34,
                       command=lambda f=f: (self.destroy(), on_pick(f))).pack(padx=10, pady=2)
        ttk.Button(self, text="Cancel", command=self.destroy).pack(pady=(6, 8))
        self.geometry("+%d+%d" % (master.winfo_pointerx() - 40, master.winfo_pointery() + 10))
        theme_tk(self)
        self.focus_force()


class BoxSignDialog(tk.Toplevel):
    def __init__(self, master, on_ok):
        super().__init__(master)
        self.title("Box Sign")
        self.transient(master)
        self.on_ok = on_ok
        self.vars = {}
        ttk.Label(self, text="Choose the plates, then pick the signal head in CADCraft.").grid(
            row=0, column=0, columnspan=4, padx=8, pady=(8, 4))
        for i, (pos, label) in enumerate([("TL", "Top left"), ("TR", "Top right"),
                                          ("BL", "Bottom left"), ("BR", "Bottom right")]):
            v = tk.StringVar()
            self.vars[pos] = v
            r, c = 1 + i // 2, (i % 2) * 2
            ttk.Label(self, text=label).grid(row=r, column=c, padx=(8, 2), pady=4, sticky="e")
            ttk.Combobox(self, textvariable=v, values=BOX_PLATES, width=8).grid(
                row=r, column=c + 1, padx=(2, 8), pady=4)
        f = ttk.Frame(self)
        f.grid(row=3, column=0, columnspan=4, pady=8)
        ttk.Button(f, text="Insert", command=self.ok).pack(side="left", padx=4)
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side="left", padx=4)
        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.destroy())
        theme_tk(self)

    def ok(self):
        plates = [self.vars[p].get().strip().upper() for p in ("TL", "BL", "TR", "BR")]
        if not any(plates):
            messagebox.showwarning("Box Sign", "Choose at least one plate.", parent=self)
            return
        self.destroy()
        self.on_ok(plates)


class StandardsDialog(tk.Toplevel):
    def __init__(self, master, on_insert):
        super().__init__(master)
        self.title("Standard Details")
        self.transient(master)
        self.on_insert = on_insert
        self.files = sorted(f[:-4] for f in os.listdir(STANDARDS) if f.lower().endswith(".dwg"))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.refresh())
        left = ttk.Frame(self)
        left.pack(side="left", fill="y", padx=8, pady=8)
        ttk.Entry(left, textvariable=self.search).pack(fill="x")
        self.lb = tk.Listbox(left, width=42, height=20, exportselection=False)
        self.lb.pack(fill="y", expand=True, pady=4)
        self.lb.bind("<<ListboxSelect>>", lambda e: self.preview())
        self.lb.bind("<Double-Button-1>", lambda e: self.insert())
        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self.pic = tk.Label(right, width=480, height=360, background="white")
        self.pic.ms_keep = True
        self.pic.pack()
        f = ttk.Frame(right)
        f.pack(pady=8)
        ttk.Button(f, text="Insert", command=self.insert).pack(side="left", padx=4)
        ttk.Button(f, text="Close", command=self.destroy).pack(side="left", padx=4)
        self.refresh()
        theme_tk(self)

    def refresh(self):
        s = self.search.get().lower()
        self.shown = [f for f in self.files if s in f.lower()]
        self.lb.delete(0, "end")
        for f in self.shown:
            self.lb.insert("end", f)
        if self.shown:
            self.lb.selection_set(0)
            self.preview()

    def selected(self):
        sel = self.lb.curselection()
        return self.shown[sel[0]] if sel else None

    def preview(self):
        n = self.selected()
        img = load_image(os.path.join(PREVIEWS, "Standards", n + ".png"), 480) if n else None
        self.pic.configure(image=img or "")
        self.pic.image = img

    def insert(self):
        n = self.selected()
        if n:
            self.destroy()
            self.on_insert(os.path.join(STANDARDS, n + ".dwg"))


class BaseMapWindow(tk.Toplevel):
    """Miscellaneous, Base Map: find a place, tick what to bring in, see it, and put it in the drawing."""
    SIZES = (100, 150, 250, 400)                    # metres each way from the middle
    COLOURS = {"kerbs": "#ffffff", "footways": "#5fb3c4", "centres": "#7d8794", "names": "#ffd600", "wall": "#d08a50", "fence": "#b08a5a", "hedge": "#58b04a",
               "trees": "#3fa35f", "furniture": "#8ab4f8", "parking": "#9aa3aa", "green": "#2f8a45", "water": "#4a86e8", "rail": "#e08a3a"}

    def __init__(self, ribbon):
        super().__init__(ribbon)
        self.ribbon = ribbon
        self.title("Base Map")
        self.transient(ribbon)
        last = ribbon.settings.get("base_map", {})
        self.half = last.get("half") if last.get("half") in self.SIZES else 150
        self.true = last.get("true", True)
        self.kinds = set(last.get("kinds", [k[0] for k in BM.KINDS if k[3]]))
        self.at = self.map = self.seen = self.shown = None      # the middle; what was found; the view: (east, north, pixels a metre)
        self.run, self.busy, self.tiles = 0, False, {}
        self.bind("<Escape>", lambda e: self.destroy())
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 2))
        f = ttk.LabelFrame(top, text="Where: postcode, grid reference, or latitude and longitude", padding=4)
        f.pack(side="left", fill="y")
        self.place = tk.StringVar(value=ribbon.last_states.get("BaseMap", ""))
        self.entry = ttk.Entry(f, textvariable=self.place, width=34)
        self.entry.pack(side="left", padx=(2, 6))
        self.entry.bind("<Return>", lambda e: self.find())
        self.find_tile = self.tile(f, "find", "Find", "Look it up. Only the place is sent.", self.p_find, self.find)
        f = ttk.LabelFrame(top, text="How big", padding=4)
        f.pack(side="left", fill="y", padx=6)
        for n in self.SIZES:
            self.tile(f, ("half", n), "%d m" % (2 * n), "A square %d m each way" % (2 * n), lambda c, n=n: self.p_size(c, n), lambda n=n: self.size(n))
        f = ttk.LabelFrame(top, text="Where in the drawing", padding=4)
        f.pack(side="left", fill="y")
        self.tile(f, ("true", True), "True place", "At its Ordnance Survey coordinates, as a survey would be. The Traffic Model then knows where it is.", self.p_grid, lambda: self.where(True))
        self.tile(f, ("true", False), "At 0,0", "The middle of the map at 0,0", self.p_zero, lambda: self.where(False))
        f = ttk.LabelFrame(self, text="What to bring in", padding=4)
        f.pack(fill="x", padx=8, pady=2)
        for k, name, tip, _ in BM.KINDS:
            self.tile(f, ("kind", k), name, tip, lambda c, k=k: self.p_kind(c, k), lambda k=k: self.tick(k))
        bottom = ttk.Frame(self)
        bottom.pack(side="bottom", fill="x", padx=8, pady=(2, 8))
        self.add_tile = self.tile(bottom, "add", "Add to drawing", "Put what is ticked in the drawing on show. One Undo takes it out.", self.p_add, self.add, w=110)
        side = ttk.Frame(bottom)
        side.pack(side="left", fill="x", expand=True, padx=8)
        self.note = tk.StringVar(value="Type a place and press Find.")
        self.note_label = ttk.Label(side, textvariable=self.note, wraplength=640, justify="left")
        self.note_label.pack(anchor="w")
        ttk.Label(side, text=BM.NOTE[1] + "\n" + BM.NOTE[0], style="Hint.TLabel", wraplength=660, justify="left").pack(anchor="w")
        self.c = tk.Canvas(self, width=780, height=470, highlightthickness=0, cursor="crosshair")
        self.c.pack(fill="both", expand=True, padx=8, pady=4)
        self.drag = None
        self.c.bind("<Configure>", lambda e: self.paint())
        self.c.bind("<Button-1>", self.down)
        self.c.bind("<B1-Motion>", self.move)
        self.c.bind("<ButtonRelease-1>", self.up)
        for ev, k in (("<Button-4>", 1.25), ("<Button-5>", 0.8)):
            self.c.bind(ev, lambda e, k=k: self.zoom(e, k))
        self.c.bind("<MouseWheel>", lambda e: self.zoom(e, 1.25 if e.delta > 0 else 0.8))
        theme_tk(self)
        self.c.configure(background="#15181d")
        self.show()
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        y = ribbon.winfo_rooty() + ribbon.winfo_height() + 10
        if y + h > self.winfo_screenheight() - 40:
            y = max(0, self.winfo_screenheight() - h - 60)
        self.geometry("+%d+%d" % (max(0, min(ribbon.winfo_rootx(), self.winfo_screenwidth() - w - 10)), y))
        self.minsize(w, min(h, 420))
        self.entry.focus_force()

    # ---- the picture buttons
    def tile(self, parent, key, title, tip, paint, press, w=58):
        f = tk.Frame(parent, highlightthickness=3, cursor="hand2")
        f.pack(side="left", padx=1)
        c = tk.Canvas(f, width=w, height=40, highlightthickness=0, cursor="hand2")
        c.pack()
        lb = tk.Label(f, text=title, font=("TkDefaultFont", 8), cursor="hand2")
        lb.pack()
        for x in (f, c, lb):
            x.bind("<Button-1>", lambda e: press())
        Tooltip(c, tip)
        self.tiles[key] = (f, c, lb, paint)
        return f

    def show(self):
        t = THEME
        for key, (f, c, lb, paint) in self.tiles.items():
            on = key[1] in self.kinds if key[0] == "kind" else getattr(self, key[0]) == key[1] if isinstance(key, tuple) else False
            able = not self.busy and (key != "add" or bool(self.map and self.kinds))
            f.configure(highlightbackground=t["accent"] if on else t["bg"], highlightcolor=t["accent"] if on else t["bg"])
            lb.configure(foreground=t["fg"] if on or key in ("find", "add") and able else t["fg_dim"])
            self.fg = t["fg"] if able else t["fg_dim"]
            c.delete("all")
            paint(c)
            if key[0] == "kind" and on:                         # a tick, so that it is not shown by colour alone
                c.create_line(44, 8, 48, 13, 55, 3, fill="#4fd15f", width=3)

    def p_find(self, c):
        c.create_oval(17, 5, 37, 25, outline=self.fg, width=3)
        c.create_line(35, 23, 44, 34, fill=self.fg, width=5, capstyle="round")

    def p_size(self, c, n):
        r = 5 + n / 32
        c.create_rectangle(29 - r, 20 - r, 29 + r, 20 + r, outline="#4fd1d9", width=2)
        c.create_line(27, 20, 32, 20, fill=self.fg)
        c.create_line(29, 17, 29, 23, fill=self.fg)

    def p_grid(self, c):
        for i in range(4):
            c.create_line(12, 5 + 10 * i, 46, 5 + 10 * i, fill="#7d8794")
            c.create_line(14 + 10 * i, 3, 14 + 10 * i, 37, fill="#7d8794")
        c.create_oval(29, 10, 39, 20, fill="#e5503c", outline="")
        c.create_polygon(30, 17, 38, 17, 34, 26, fill="#e5503c")

    def p_zero(self, c):
        c.create_line(14, 36, 14, 6, fill=self.fg, width=2, arrow="last")
        c.create_line(12, 34, 48, 34, fill=self.fg, width=2, arrow="last")
        c.create_text(30, 20, text="0,0", fill=self.fg, font=("TkDefaultFont", 9, "bold"))

    def p_add(self, c):
        c.create_rectangle(22, 6, 58, 36, outline=self.fg, width=2)
        c.create_line(22, 26, 36, 26, 36, 36, fill=self.fg, width=2)
        c.create_line(58, 16, 46, 16, 46, 6, fill=self.fg, width=2)
        c.create_oval(66, 12, 86, 32, fill="#3cbe50", outline="")
        c.create_line(70, 22, 82, 22, fill="#ffffff", width=3)
        c.create_line(76, 16, 76, 28, fill="#ffffff", width=3)

    def p_kind(self, c, k):
        col, W = self.COLOURS, 58
        road = "#5b626d"
        if k in ("kerbs", "footways"):
            c.create_rectangle(0, 14, W, 32, fill=road, outline="")
            c.create_rectangle(20, 0, 34, 14, fill=road, outline="")
            for pts in ((0, 14, 14, 14, 20, 8, 20, 0), (W, 14, 40, 14, 34, 8, 34, 0), (0, 32, W, 32)):
                c.create_line(*pts, fill=THEME["fg"] if k == "kerbs" else "#8b929c", width=3 if k == "kerbs" else 1, smooth=False)
            if k == "footways":
                for pts in ((0, 9, 10, 9, 14, 5, 14, 0), (W, 9, 44, 9, 40, 5, 40, 0), (0, 37, W, 37)):
                    c.create_line(*pts, fill="#28b4c8", width=3)
        elif k == "centres":
            c.create_rectangle(0, 10, W, 32, fill=road, outline="")
            c.create_line(0, 21, W, 21, fill="#ffffff", width=2, dash=(6, 4))
        elif k == "names":
            c.create_rectangle(3, 11, 55, 29, fill="#ffffff", outline="#15181d", width=2)
            c.create_text(29, 20, text="High St", fill="#15181d", font=("TkDefaultFont", 8, "bold"))
        elif k == "buildings":
            c.create_polygon(6, 18, 17, 7, 28, 18, fill="#e5503c")
            c.create_rectangle(8, 18, 26, 37, fill="#c08a5a", outline="")
            c.create_rectangle(31, 9, 46, 37, fill="#9aa3af", outline="")
            for x, y in ((11, 22), (19, 22), (34, 13), (40, 13), (34, 21), (40, 21), (34, 29), (40, 29)):
                c.create_rectangle(x, y, x + 3, y + 5, fill="#ffe98a", outline="")
        elif k == "walls":
            for r in range(3):
                for i in range(-1, 4):
                    x = 4 + i * 11 + (r % 2) * 5
                    c.create_rectangle(max(x, 3), 12 + r * 8, min(max(x + 10, 3), 34), 19 + r * 8, fill="#b0603f", outline="")
            c.create_oval(36, 15, 56, 37, fill="#3f8f3a", outline="")
        elif k == "trees":
            c.create_rectangle(26, 24, 31, 38, fill="#8a5a3a", outline="")
            c.create_oval(15, 3, 42, 28, fill="#3f9f4a", outline="")
        elif k == "furniture":
            c.create_line(16, 38, 16, 6, 27, 6, fill=self.fg, width=2)
            c.create_oval(24, 5, 32, 10, fill="#ffe98a", outline="")
            c.create_rectangle(38, 20, 46, 38, fill="#e5503c", outline="")
            c.create_oval(37, 15, 47, 25, fill="#e5503c", outline="")
        elif k == "parking":
            c.create_rectangle(16, 5, 42, 35, fill="#2f6fd0", outline="#ffffff", width=2)
            c.create_text(29, 20, text="P", fill="#ffffff", font=("TkDefaultFont", 15, "bold"))
        elif k == "green":
            c.create_rectangle(4, 6, 54, 21, fill="#3f9f4a", outline="")
            c.create_line(4, 28, 14, 24, 24, 30, 34, 24, 44, 30, 54, 26, fill="#4a86e8", width=4, smooth=True)
            c.create_line(4, 36, 14, 32, 24, 38, 34, 32, 44, 38, 54, 34, fill="#4a86e8", width=4, smooth=True)
        else:
            for x in range(8, 54, 9):
                c.create_line(x, 10, x, 32, fill="#a0714a", width=4)
            for y in (15, 27):
                c.create_line(2, y, 56, y, fill=self.fg, width=2)

    # ---- what is chosen
    def keep(self):
        self.ribbon.settings["base_map"] = {"half": self.half, "true": self.true, "kinds": sorted(self.kinds)}
        save_ribbon_settings(self.ribbon.settings)

    def tick(self, k):
        self.kinds ^= {k}
        self.keep()
        self.show()
        self.sort()

    def where(self, v):
        self.true = v
        self.keep()
        self.show()

    def size(self, n):
        if self.busy:
            return
        self.half, self.shown = n, None
        self.keep()
        self.show()
        if self.at and n > self.map["r"]:
            self.look()
        else:
            self.sort()

    def say(self, text, bad=False):
        self.note.set(text)
        self.note_label.configure(foreground="#ff8a7a" if bad and self.ribbon.theme.get() == "dark" else "#c02020" if bad else THEME["fg"])

    # ---- finding it, out of the window's way
    def find(self):
        if self.place.get().strip():
            self.ribbon.last_states["BaseMap"] = self.place.get()
            self.look(self.place.get())
        else:
            self.say("Type a postcode, a grid reference such as TQ 300 800, or a latitude and longitude.", True)

    def look(self, text=None, at=None):
        if self.busy:
            return
        self.run += 1
        run, at, r, ribbon = self.run, at or self.at, self.half, self.ribbon

        def end(m, why):
            if not self.winfo_exists() or run != self.run:
                return
            self.busy = False
            if m:
                self.map, self.at, self.shown = m, m["at"], None
                self.say("Click the map to move the middle. Drag it to look around, and turn the wheel to zoom."
                         + ("" if m["shift"] else " There was too little to line it up with, so it may be a few metres out."))
            else:
                self.say(why, True)
            self.show()
            self.sort()

        def go():
            m, why = None, ""
            try:
                m = BM.look(*(B_.find(text) if text else at), r)
            except B_.Trouble as x:
                why = str(x)
            except Exception as x:
                why = "The map could not be read: %s" % x
            ribbon.after(0, lambda: end(m, why))
        self.busy = True
        self.say("Looking at the map. This takes a few seconds...")
        self.show()
        threading.Thread(target=go, daemon=True).start()

    def box(self):
        (e, n), h = self.at, self.half
        return e - h, n - h, e + h, n + h

    # ---- the map
    def sort(self):
        """Work out what is ticked, for the picture and to draw."""
        self.seen = (BM.items(self.map, self.kinds, self.box()), BM.houses(self.map, self.box()) if "buildings" in self.kinds else []) if self.map else None
        self.paint()

    def spot(self, p):
        x, y, k = self.shown
        return self.c.winfo_width() / 2 + (p[0] - x) * k, self.c.winfo_height() / 2 - (p[1] - y) * k

    def down(self, e): self.drag = [e.x, e.y, False]

    def move(self, e):
        d = self.drag
        if self.shown and d and (d[2] or abs(e.x - d[0]) + abs(e.y - d[1]) > 5):
            x, y, k = self.shown
            self.shown = x - (e.x - d[0]) / k, y + (e.y - d[1]) / k, k
            self.drag = [e.x, e.y, True]
            self.paint()

    def up(self, e):
        d, self.drag = self.drag, None
        if self.shown and d and not d[2] and not self.busy:
            x, y, k = self.shown
            self.look(at=(x + (e.x - self.c.winfo_width() / 2) / k, y - (e.y - self.c.winfo_height() / 2) / k))

    def zoom(self, e, by):
        if self.shown:
            x, y, k = self.shown
            n = min(max(k * by, 0.4), 40)
            dx, dy = e.x - self.c.winfo_width() / 2, e.y - self.c.winfo_height() / 2
            self.shown = x + dx / k - dx / n, y - dy / k + dy / n, n
            self.paint()

    def paint(self):
        c, W, H = self.c, self.c.winfo_width(), self.c.winfo_height()
        c.delete("all")
        if W < 10 or not self.seen:
            return
        if self.shown is None:
            self.shown = (*self.at, min(W, H) / 2.1 / self.half)
        k, (things, houses) = self.shown[2], self.seen
        flat = lambda ps: [v for p in ps for v in self.spot(p)]
        for r in self.map["roads"]:                             # what is round about, faintly
            c.create_line(*flat(r["pts"]), fill="#262b33", width=max(1, r["w"] * k), capstyle="round", joinstyle="round")
        for h in houses:
            c.create_polygon(*flat(h["ring"]), fill="#4d4138", outline="#a08a74")
        for key, ts in sorted(things.items(), key=lambda q: q[0] in ("kerbs", "names")):
            for t in ts:
                if t[0] == "line":
                    ps = t[1] + t[1][:1] * t[2]
                    out = [ps[0][0]]
                    for (a, b), (q, _) in zip(ps, ps[1:]):
                        out += BM.bow(a, q, b, 5)[1:]
                    c.create_line(*flat(out), fill=self.COLOURS[key], width=2 if key == "kerbs" else 1)
                elif t[0] == "ring":
                    x, y = self.spot(t[1])
                    r = max(t[2] * k, 1.5)
                    c.create_oval(x - r, y - r, x + r, y + r, outline=self.COLOURS[key])
                elif key == "names" or k > 7:
                    x, y = self.spot(t[1])
                    c.create_text(x, y, text=t[4], fill=self.COLOURS[key], anchor="center" if key == "names" else "w", angle=math.degrees(t[2]), font=("TkDefaultFont", 8))
        x0, y0, x1, y1 = self.box()
        c.create_rectangle(*self.spot((x0, y1)), *self.spot((x1, y0)), outline="#4fd1d9", width=2, dash=(6, 4))
        x, y = self.spot(self.at)
        c.create_line(x - 7, y, x + 7, y, fill="#4fd1d9", width=2)
        c.create_line(x, y - 7, x, y + 7, fill="#4fd1d9", width=2)
        n = next((n for n in (5, 10, 20, 50, 100, 200) if n * k > 50), 200)
        c.create_line(12, H - 12, 12 + n * k, H - 12, fill="#f0f0f0", width=3)
        c.create_text(12, H - 22, text="%d m" % n, anchor="w", fill="#f0f0f0", font=("TkDefaultFont", 8))

    # ---- into the drawing
    def add(self):
        if self.busy or not self.seen or not self.kinds:
            return
        ribbon, (things, houses), at, box = self.ribbon, self.seen, self.at, self.box()
        fit = B_.Fit() if self.true else B_.Fit(0.0, *at)
        stamp = "%.0f,%.0f,%d,%d" % (*at, self.half, self.true)
        bridge = ribbon.runner.bridge
        names = dict((k[0], k[1]) for k in BM.KINDS)

        class Link(cad.Cad):                                    # the Traffic Model's way of asking, over the ribbon's own link
            def tool(self, name, **args): return bridge.tool(name, **args)

        def end(text, bad=False, then=None):
            if self.winfo_exists():
                self.busy = False
                self.say(text, bad)
                self.show()
                if then:
                    then()

        def ask(*a):                                            # in place of the ribbon's own question, if that is showing
            if ribbon.units_window and ribbon.units_window.winfo_exists():
                ribbon.units_window.destroy()
            ribbon.units_window = UnitsDialog(ribbon, *a)

        def job():
            try:
                bridge.tool("cancel")
                link = Link("", ribbon.connect)
                docs = bridge.tool("ui_inspect")["session"]["documents"]
                doc = next((d for d in docs if d.get("active")), None)
                if not doc:
                    raise RuntimeError("Open a drawing in CADCraft first")
                units = int(float(link.lisp('(getvar "insunits")')))
                if units not in METRIC_UNITS:
                    drawing, title, n = doc.get("path") or doc.get("title"), doc.get("title") or "this drawing", doc.get("entities") or 0

                    def chosen(drawing, units):
                        if units:
                            ribbon.set_units(drawing, units)
                            self.add()
                    ribbon.after(0, lambda: end("Say what the drawing's units are, and it will be added.", False,
                                                lambda: ask(drawing, title, units, n, chosen)))
                    return
                S = {4: 1000.0, 5: 100.0, 6: 1.0}[units]
                there = BM.stamped(link, [BM.LAYERS[k][0] for k in [*things, "note"]], stamp)
                new = {k: v for k, v in things.items() if BM.LAYERS[k][0] not in there}
                have = {d[3] for d in B_.drawn(link)} if houses else set()
                more = [h for h in houses if h["id"] not in have]
                if not new and not more:
                    ribbon.after(0, lambda: end("It is all in the drawing already. Nothing was added."))
                    return
                link.lisp(BM.code(new, fit, S, stamp, box, more, BM.LAYERS["note"][0] not in there))
                if not doc.get("entities"):
                    link.run("zoom", mode="extents")
                n = sum(len(v) for v in new.values()) + len(more)
                part = {names.get(k) or names["walls" if k in BM.PARTS["walls"] else "green"] for k in list(things) + ["buildings"] * bool(houses)}
                kept = " What was there already was left alone." if len(new) < len(things) or len(more) < len(houses) else ""
                ribbon.after(0, lambda: end("Added to the drawing: %s.%s Undo takes it out." % (", ".join(k[1].lower() for k in BM.KINDS if k[1] in part), kept)))
            except Exception as x:
                why = str(x)
                ribbon.after(0, lambda: end("It was not added. " + why, True))
                raise
        self.busy = True
        self.say("Adding it to the drawing...")
        self.show()
        ribbon.runner.submit(job, "Base map")


# The original Settings form: tab -> groups (title, column, fields)
# field: (xml key, label, kind, hint)   kind: text | colour | check | wide
SETTINGS_TABS = [
    ("Signals", [
        ("Signals", 0, [("SignalsLayer", "Layer", "text", ""), ("SignalsColour", "Colour", "colour", ""),
                        ("PedestrianScale", "Ped Symbol Size (%)", "text", ""),
                        ("BoxSignScale", "Box Sign Size (%)", "text", "")]),
        ("Phase Letter", 0, [("PhaseLetterLayer", "Layer", "text", ""), ("PhaseLetterColour", "Colour", "colour", ""),
                             ("PhaseLetterScale", "Size (%)", "text", "")]),
        ("Pole Numbers", 0, [("PoleNumberLayer", "Layer", "text", ""), ("PoleNumberColour", "Colour", "colour", ""),
                             ("PoleNumberScale", "Size (%)", "text", "")]),
        ("Signal Visibility", 1, [("VisibilityLayer", "Layer", "text", ""), ("VisibilityColour", "Colour", "colour", ""),
                                  ("ConeAngle", "Cone Angle (degrees)", "text", "(30 each side)"),
                                  ("ConeLength", "Cone Length (m)", "text", "(50 from the stop line)")]),
        ("Furniture", 1, [("FurnitureLayer", "Layer", "text", ""), ("FurnitureColour", "Colour", "colour", "")]),
        ("Lamp Columns", 1, [("LampLayer", "Layer", "text", ""), ("LampColour", "Colour", "colour", "")]),
        ("Phase and Head Table", 1, [("PhaseTableLayer", "Layer", "text", ""), ("PhaseTableColour", "Colour", "colour", ""),
                                     ("PhaseReach", "Letter to Head, at Most (m)", "text", "")])]),
    ("Urban 64", [
        ("Signals", 0, [("Urban64SignalsLayer", "Layer", "text", ""), ("Urban64SignalsColour", "Colour", "colour", "")]),
        ("Phase Letter", 0, [("Urban64PhaseLettersLayer", "Layer", "text", ""), ("Urban64PhaseLettersColour", "Colour", "colour", "")]),
        ("Pole Numbers", 0, [("Urban64PoleNumbersLayer", "Layer", "text", ""), ("Urban64PoleNumbersColour", "Colour", "colour", "")]),
        ("Signal Visibility", 1, [("Urban64VisibilityLayer", "Layer", "text", ""), ("Urban64VisibilityColour", "Colour", "colour", "")]),
        ("Overhead Power Cable", 1, [("Urban64PowerLayer", "Layer", "text", ""), ("Urban64PowerColour", "Colour", "colour", "")]),
        ("Overhead Data Cable", 1, [("Urban64DataLayer", "Layer", "text", ""), ("Urban64DataColour", "Colour", "colour", "")]),
        ("Urban 64 Equipment Schedule", 0, [("Urban64ScheduleLayer", "Layer", "text", ""), ("Urban64ScheduleColour", "Colour", "colour", "")]),
        ("Urban 64 Phase and Head Table", 1, [("Urban64PhaseTableLayer", "Layer", "text", ""), ("Urban64PhaseTableColour", "Colour", "colour", "")])]),
    ("Cables", [
        ("Chamber Labels", 0, [("ChamberLabelLayer", "Layer", "text", ""), ("ChamberLabelColour", "Colour", "colour", ""),
                               ("ChamberTextHeight", "Text Height (mm)", "text", ""),
                               ("ChamberCover", "Usual Cover Class", "text", "(A15, B125, C250, D400...)")]),
        ("Cable and Chamber Schedule", 1, [("CableTableLayer", "Layer", "text", ""), ("CableTableColour", "Colour", "colour", ""),
                                           ("DuctReach", "Duct End to Chamber, at Most (m)", "text", ""),
                                           ("CableSpare", "Spare Cable at Each End (m)", "text", "")])]),
    ("Key Builder", [
        (None, 0, [("KeyStyle", "Key Style", "choice:List,Table", "(Table matches the schedules)"),
                   ("KeyLayer", "Key Layer", "text", ""), ("KeyColour", "Key Colour", "colour", "")]),
        ("Key Headings Enable/Disable", 0, [
            ("HeadingEnablePoles", "Poles", "check", ""), ("HeadingEnablePrimarySigs", "Primary Signals", "check", ""),
            ("HeadingEnableSecSigs", "Secondary Signals", "check", ""), ("HeadingEnablPedSigs", "Pedestrian Signals", "check", ""),
            ("HeadingEnableSignalEquip", "Signal Equipment", "check", ""), ("HeadingEnableDetection", "Detection", "check", ""),
            ("HeadingEnableMiscallaneous", "Miscellaneous", "check", ""), ("HeadingEnableDucting", "Ducting", "check", ""),
            ("HeadingEnableSpInstructions", "Special Instructions", "check", ""), ("*SETALL*", "", "setall", "")]),
        ("Instructions/Notes", 1, [("HeadingTitleSpInstructions", "Title", "wide", ""),
                                   ("HeadingBodySpInstructions", "Default Text", "wide", "")]),
        ("Settings", 1, [("KeyTextHeight", "Text Height (m)", "text", "(Default 0.5)"),
                         ("KeySpacing", "Line Spacing, List (m)", "text", "(Default 1.1)"),
                         ("KeyRotation", "Symbol Rotation (radians)", "text", "(Default 1.57)"),
                         ("KeyScale", "Symbol Scale", "text", "(Default 1.0)")])]),
    ("Lining", [
        (None, 0, [("LiningLayer", "Lining Layer", "text", ""), ("LiningColour", "Lining Colour", "colour", ""),
                   ("YellowColour", "Yellow Lines Colour", "colour", ""),
                   ("RedColour", "Red Lines Colour", "colour", "")]),
        ("Hatching", 0, [("HatchingSpacing", "Spacing (mm)", "text", ""), ("HatchingOffset", "Offset (mm)", "text", ""),
                         ("HatchingWidth", "Width (mm)", "text", ""),
                         ("HatchingLines", "Boundary lines (4-2 or 6-3)", "text", "")])]),
    ("Staging", [
        ("Staging", 0, [("StagingLayer", "Staging Layer", "text", ""), ("StagingColour", "Staging Colour", "colour", ""),
                   ("StageLetterScale", "Phase letter Size %", "text", ""), ("StageBoxScale", "Stage Box Size %", "text", ""),
                   ("StageArrowScale", "Arrow Size %", "text", "")]),
        ("Intergreens", 1, [("IntergreenLayer", "Paths Layer", "text", "(and calculations)"),
                            ("IntergreenColour", "Paths Colour", "colour", ""),
                            ("IntergreenMatrixLayer", "Matrix Layer", "text", ""),
                            ("IntergreenMatrixColour", "Matrix Colour", "colour", ""),
                            ("IntergreenTextHeight", "Text Height (mm)", "text", ""),
                            ("WalkingSpeed", "Walking Speed (m/s)", "text", "(1.2, or 1.0)")])]),
    ("Crossings", [
        ("Advanced Stop Lines", 0, [("ASLDepth", "Stop Lines Apart (m)", "text", "(4 to 7.5)"),
                                    ("ASLStopLine", "Stop Line Width (mm)", "text", "(200 or 300)"),
                                    ("ASLLaneWidth", "Cycle Lane Width (m)", "text", "(1.5 or more)"),
                                    ("ASLLaneLength", "Cycle Lane Length (m)", "text", ""),
                                    ("ASLCentreLine", "Line Along the Centre", "text", "(Yes, or No beside a kerb)"),
                                    ("ASLSurfacing", "Coloured Surfacing", "text", "(None, Green or Red)")]),
        ("Dimensions", 0, [("DimensionLayer", "Layer", "text", ""), ("DimensionColour", "Colour", "colour", ""),
                           ("DimensionTextHeight", "Text Height (mm)", "text", "")]),
        ("Zig-Zags and Crossings", 0, [("ZigZagMarks", "Zig-Zag Marks Each Side", "text", "(8 is standard, 2 to 18)"),
                                  ("ZigZagOffset", "Zig-Zags from the Kerb (mm)", "text", "(normally up to 250)"),
                                  ("FootwayWidth", "Footway Width (m)", "text", "(stem of the L paving)")]),
        ("Zebra Crossing", 0, [("ZebraStripeWidth", "Stripe Width (mm)", "text", "(500 to 715, fitted to the road)"),
                               ("ZebraStuds", "Road Studs", "text", "(Yes or No)"),
                               ("GlobeLayer", "Yellow Globe Layer", "text", ""), ("GlobeColour", "Yellow Globe Colour", "colour", "")]),
        ("Detection Zones", 1, [("DetectionLayer", "Layer", "text", ""), ("DetectionColour", "Colour", "colour", ""),
                                ("KerbsideZoneDepth", "Kerbside Depth (m)", "text", "")]),
        ("Dropped Kerbs", 1, [("DroppedKerbLayer", "Layer", "text", ""), ("DroppedKerbColour", "Colour", "colour", ""),
                              ("KerbHeight", "Kerb Height (mm)", "text", ""),
                              ("KerbDropperLength", "Dropper Length (mm)", "text", ""),
                              ("RampGradient", "Footway Ramp 1 in", "text", "(20, or 12 at the steepest)")]),
        ("Tactile Paving", 1, [("TactileLayer", "Layer", "text", ""), ("TactileColour", "Colour", "colour", ""),
                               ("TactileSize", "Slab Size (mm)", "text", "")]),
        ("Labels", 1, [("CrossingTextHeight", "Text Height (mm)", "text", "(zones and dropped kerbs)")])]),
    ("Loops", [
        ("Loop", 0, [("LoopLayer", "Layer", "text", ""), ("LoopColour", "Colour", "colour", ""),
                     ("LoopLineWidth", "Line Width (mm)", "text", "")]),
        ("Label", 1, [("LableLayer", "Layer", "text", ""), ("LableColour", "Colour", "colour", ""),
                      ("LableSize", "Size %", "text", "")]),
        ("Loop Table", 1, [("LoopTableLayer", "Layer", "text", ""), ("LoopTableColour", "Colour", "colour", ""),
                           ("LoopDetailSize", "Standard Details Size (%)", "text", "(Default 35)")]),
        ("Automatic Loops", 0, [("LoopLaneWidth", "Lane Width (m)", "text", "(Default 3.0)"),
                                ("LoopSpeedDepth", "SA/SD Loop Depth (m)", "text", "(Default 1.8)"),
                                ("LoopSpeedSpacing", "SA/SD Pair Spacing (m)", "text", "Upstream edge to edge (default 3.66)"),
                                ("LoopsSystemD", "System D", "wide", "Name and metres from the stop line"),
                                ("LoopsSA", "SA", "wide", "Speed assessment (TAL 2/03)"),
                                ("LoopsSDE2", "Double SDE", "wide", "85th percentile 35-45 mph"),
                                ("LoopsSDE3", "Triple SDE", "wide", "85th percentile over 45 mph"),
                                ("LoopsMOVA", "MOVA", "wide", "e.g. IN 100, X 40"),
                                ("LoopsCustom", "Custom", "wide", "")])]),
    ("Other", [
        ("Ducting", 0, [("DuctLayer", "Layer", "text", ""), ("DuctColour", "Colour", "colour", "")]),
        ("Standard Details", 0, [("StandardsLayer", "Layer", "text", ""), ("StandardsColour", "Colour", "colour", ""),
                                 ("StandardsSize", "Size (%)", "text", "")]),
        ("Nag Screens", 1, [("UnitsCheck", "Units Not Set or Not Metric", "check", "")]),
        ("Drawing Frame", 1, [("FrameLayer", "Layer", "text", ""), ("FrameColour", "Colour", "colour", "")]),
        ("Equipment Schedule", 1, [("ScheduleLayer", "Layer", "text", ""), ("ScheduleColour", "Colour", "colour", ""),
                                   ("ScheduleTextHeight", "Text Height (mm)", "text", "(Default 500, all schedules)")])]),
    ("Swept Paths", [
        ("Swept Paths", 0, [("SweptPathLayer", "Layer", "text", "(the guides go on <layer>_Guides)"),
                            ("SweptPathColour", "Colour", "colour", "(the tracks)"),
                            ("SweptPathVehicleColour", "Vehicle Colour", "colour", "(the outlines)"),
                            ("SweptPathOutlines", "Outlines Every (m)", "text", "(0 for only at the clicks)"),
                            ("SweptPathTextHeight", "Note Text Height (mm)", "text", "(Default 500)")]),
        ("Note", 1, [("*NOTE*", "Example sizes: check them against the vehicles your scheme must take,\n"
                                "for example the FTA design vehicles or the bus operator's own.", "note", "")]),
        ("Car", 0, [("SPCar" + k, t, "text", "") for k, t in SP_SIZES]),
        ("Bus", 1, [("SPBus" + k, t, "text", "") for k, t in SP_SIZES]),
        ("Refuse Vehicle", 0, [("SPRefuse" + k, t, "text", "") for k, t in SP_SIZES]),
        ("Rigid HGV", 1, [("SPRigid" + k, t, "text", "") for k, t in SP_SIZES]),
        ("Articulated HGV", 0, [("SPArtic" + k, t, "text", "") for k, t in SP_ARTIC_SIZES])]),
    ("Signs", [
        ("Signs General", 0, [("SignsLayer", "Layer", "text", ""), ("SignsScale", "Size (%)", "text", "")]),
        ("Temporary Signs", 0, [("TempSignsLayer", "Layer", "text", ""), ("TempSignsScale", "Size (%)", "text", "")]),
        ("Advisory Signs", 0, [("AdvisorySignsLayer", "Layer", "text", ""), ("AdvisorySignsScale", "Size (%)", "text", "")]),
        ("Traffic Management", 0, [("TMLayer", "Layer", "text", ""),
                                   ("TMSignsScale", "Size (%)", "text", "(not cones and barriers)")])]),
]

# keys the original form used that the settings file may not have yet
SETTINGS_DEFAULTS = {"LampLayer": "MS_Lamp_Columns", "LampColour": "(7) White", "SignsScale": "100", "TempSignsScale": "100", "AdvisorySignsScale": "100", "TMSignsScale": "100",
                     "BoxSignScale": "100", "KeyStyle": "List", "PhaseTableLayer": "MS_Phase_Table", "PhaseTableColour": "(7) White", "PhaseReach": "5", 
                     "ChamberLabelLayer": "MS_Chamber_Labels", "ChamberLabelColour": "(3) Green", "ChamberTextHeight": "400", 
                     "ChamberCover": "B125", "LoopTableLayer": "MS_Loop_Table", "LoopTableColour": "(7) White", "LoopDetailSize": "35", "CableTableLayer": "MS_Cable_Schedule", "CableTableColour": "(7) White", 
                     "DuctReach": "1.5", "CableSpare": "2", "ASLDepth": "5", "ASLStopLine": "200", "ASLLaneWidth": "1.5", "ASLLaneLength": "10",
                     "ASLCentreLine": "Yes", "ASLSurfacing": "None", "DetectionLayer": "MS_Detection",
                     "DetectionColour": "(4) Cyan", "KerbsideZoneDepth": "2", "DroppedKerbLayer": "MS_DroppedKerb",
                     "DroppedKerbColour": "(30) Orange", "KerbHeight": "100", "KerbDropperLength": "915",
                     "RampGradient": "20", "CrossingTextHeight": "300", "ZigZagMarks": "8",
                     "ZigZagOffset": "200", "ZigZagBlock": "No", "FootwayWidth": "2", "DimensionLayer": "MS_Dimensions",
                     "DimensionColour": "(7) White", "DimensionTextHeight": "300",
                     "VisibilityLayer": "MS_Visibility", "VisibilityColour": "(3) Green", "ConeAngle": "30", "ConeLength": "50", "IntergreenLayer": "MS_Intergreen", "IntergreenColour": "(6) Magenta", "IntergreenMatrixLayer": "MS_Intergreen_Matrix", "IntergreenMatrixColour": "(7) White", "IntergreenTextHeight": "500", "WalkingSpeed": "1.2", "YellowColour": "(52) Yellow Line", "RedColour": "(1) Red", "PedestrianScale": "100", "StageArrowScale": "100", "PurgeScale": "False",
                     "SetPSLTSCALE": "False", "ScaleList": "MS 1:100,100,1",
                     "SweptPathLayer": "MS_SweptPath", "SweptPathColour": "(6) Magenta", "SweptPathOutlines": "10", "SweptPathTextHeight": "500",
                     "SweptPathVehicleColour": "(132)",
                     "SweptPathBlock": "No", "LoopLaneWidth": "3.0", "LoopSpeedDepth": "1.8", "LoopSpeedSpacing": "3.66", "LoopsSystemD": "X 39, Y 25, Z 12",
                     "LoopsSA": "SA 151, X 39, Y 25, Z 12",
                     "LoopsSDE2": "SD 79, X 39, Y 25, Z 12", "LoopsSDE3": "SD2 159, SD1 91, X 39, Y 25, Z 12", "LoopsMOVA": "IN 100, X 40", "LoopsCustom": "A 40"}
SETTINGS_DEFAULTS.update({k: "(6) Magenta" if kind == "colour" else "MS_Urban64_" + k[7:-5] for t, gs in SETTINGS_TABS if t == "Urban 64" for _g, _c, fs in gs for k, _l, kind, _h in fs})
SETTINGS_DEFAULTS.update({"Urban64PowerColour": "(30) Orange", "Urban64DataColour": "(150)", "Urban64ScheduleColour": "(7) White", "Urban64PhaseTableColour": "(7) White"})
SETTINGS_DEFAULTS.update({"SP%s%s" % (n, k): "%g" % v for n, _t, d in SP_VEHICLES for (k, _l), v in zip(SP_SIZES + SP_TRAILER, d)})

ORIGINAL_COLOURS = [colour_text(n) for n in range(1, 8)]


def setting_defaults():
    """The values Reset puts back: MiniSignals defaults.xml, over the built-in ones."""
    d = dict(SETTINGS_DEFAULTS)
    try:
        d.update(read_settings(DEFAULTS_XML)[1])
    except OSError:
        pass
    return d


class ColourPicker(tk.Toplevel):
    """All 255 index colours, laid out like CAD's own Select Color window."""
    CW, CH = 23, 19                              # one cell of the main grid

    def __init__(self, master, title, text, default, on_pick):
        super().__init__(master)
        self.title("Select Colour - " + title)
        self.transient(master)
        self.resizable(False, False)
        self.on_pick, self.cells = on_pick, {}
        cw, ch = self.CW, self.CH
        self.cv = tk.Canvas(self, width=24 * cw + 2, height=10 * ch + 2 * 26 + 24, highlightthickness=0)
        self.cv.pack(padx=10, pady=(10, 4))
        for hue in range(24):                    # darkest at the top and bottom, as in CAD
            for row, shade in enumerate((8, 6, 4, 2, 0, 1, 3, 5, 7, 9)):
                self.cell((hue + 1) * 10 + shade, hue * cw, row * ch, cw, ch)
        y = 10 * ch + 12
        for n in range(1, 10):
            self.cell(n, (n - 1) * 30, y, 30, 24)
        for n in range(250, 256):
            self.cell(n, 24 * cw - (256 - n) * 30, y, 30, 24)
        self.mark = self.cv.create_rectangle(0, 0, 0, 0, width=2, state="hidden")
        self.mark2 = self.cv.create_rectangle(0, 0, 0, 0, state="hidden")
        self.info = self.cv.create_text(0, y + 38, anchor="w", fill=THEME["fg_dim"])
        self.cv.bind("<Motion>", self.hover)
        self.cv.bind("<Leave>", lambda e: self.cv.itemconfigure(self.info, text=self.HELP))
        self.cv.itemconfigure(self.info, text=self.HELP)
        self.cv.bind("<Button-1>", self.click)
        self.cv.bind("<Double-Button-1>", lambda e: self.at(e) and self.ok())
        f = ttk.Frame(self)
        f.pack(fill="x", padx=10, pady=(4, 10))
        ttk.Label(f, text="Colour").pack(side="left")
        self.var = tk.StringVar()
        self.entry = ttk.Entry(f, textvariable=self.var, width=16)
        self.entry.pack(side="left", padx=6)
        self.show = tk.Label(f, width=5, relief="solid", borderwidth=1)
        self.show.ms_keep = True
        self.show.pack(side="left")
        ttk.Button(f, text="OK", command=self.ok).pack(side="right")
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        dn = colour_number(default or "")
        if dn:
            ttk.Button(f, text="Default: " + colour_text(dn),
                       command=lambda: self.var.set(colour_text(dn))).pack(side="right")
        self.var.trace_add("write", lambda *a: self.changed())
        self.var.set(text)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.ok())
        theme_tk(self)
        self.update_idletasks()
        self.geometry("+%d+%d" % (max(0, min(master.winfo_pointerx() - 60, self.winfo_screenwidth() - self.winfo_reqwidth() - 10)),
                                  max(0, min(master.winfo_pointery() + 16, self.winfo_screenheight() - self.winfo_reqheight() - 60))))
        self.wait_visibility()
        self.grab_set()
        self.entry.focus_set()
        self.entry.selection_range(0, "end")

    HELP = "Click a colour, or type its number (1 to 255)."

    def cell(self, n, x, y, w, h):
        i = self.cv.create_rectangle(x + 1, y + 1, x + w - 1, y + h - 1, fill=index_hex(n),
                                     outline=THEME["border"] if n in (7, 255) else "")
        self.cells[i] = n
        self.cells[-n] = (x, y, x + w, y + h)

    def at(self, e):
        """The colour under the mouse, or None."""
        for i in self.cv.find_overlapping(e.x, e.y, e.x, e.y):
            if i in self.cells:
                return self.cells[i]
        return None

    def hover(self, e):
        n = self.at(e)
        self.cv.itemconfigure(self.info, text="%s    Red, green, blue: %d, %d, %d%s" % (
            (colour_text(n),) + index_rgb(n) + ("    (black on a white background)" if n == 7 else "",))
            if n else self.HELP)

    def click(self, e):
        n = self.at(e)
        if n:
            self.var.set(colour_text(n))

    def changed(self):
        n = colour_number(self.var.get())
        self.show.configure(background=index_hex(n) if n else THEME["bg"], text="" if n else "?",
                            foreground=THEME["fg"])
        for m in (self.mark, self.mark2):
            self.cv.itemconfigure(m, state="normal" if n else "hidden")
        if n:
            x0, y0, x1, y1 = self.cells[-n]
            self.cv.coords(self.mark, x0 + 1, y0 + 1, x1 - 1, y1 - 1)
            self.cv.coords(self.mark2, x0 + 2, y0 + 2, x1 - 3, y1 - 3)
            self.cv.itemconfigure(self.mark, outline="#ffffff")
            self.cv.itemconfigure(self.mark2, outline="#000000")

    def ok(self):
        n = colour_number(self.var.get())
        if not n:
            messagebox.showwarning("Select Colour", "Type a colour number from 1 to 255.", parent=self)
            return
        self.destroy()
        self.on_pick(colour_text(n))


class SettingsDialog(tk.Toplevel):
    """Settings in tabs, laid out like the original Mini Signals settings form."""

    def __init__(self, master):
        super().__init__(master)
        self.title("Mini Signals Settings")
        self.transient(master)
        current = dict(read_settings()[1])
        self.defaults = setting_defaults()
        self.note_timer = None
        self.vars = {}
        self.nb = nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        for tab, groups in SETTINGS_TABS:
            page = ttk.Frame(nb, padding=8)
            nb.add(page, text=tab)
            rows = [0, 0]
            for title, col, fields in groups:
                box = ttk.LabelFrame(page, text=title, padding=6) if title else ttk.Frame(page, padding=(6, 2))
                box.grid(row=rows[col], column=col, sticky="new", padx=4, pady=4)
                rows[col] += 1
                self.add_fields(box, fields, current, title)
        f = ttk.Frame(self)
        f.pack(fill="x", padx=6, pady=(0, 6))
        ttk.Button(f, text="Save and Close", command=self.save_and_close).pack(side="right", padx=4)
        ttk.Button(f, text="Save", command=self.save).pack(side="right")
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        self.reset_btn = ttk.Button(f, command=self.reset_page)
        self.reset_btn.pack(side="left", padx=4)
        self.reset_note = ttk.Label(f, style="Hint.TLabel")
        self.reset_note.pack(side="left", padx=6)
        nb.bind("<<NotebookTabChanged>>", self.page_changed)
        self.page_changed()
        for v in self.vars.values():
            v.trace_add("write", lambda *_a: self.reset_note.configure(text=""))
        self.bind("<Escape>", lambda e: self.destroy())
        theme_tk(self)

    def page_changed(self, _e=None):
        self.reset_btn.configure(text="Reset %s to Defaults" % self.nb.tab("current", "text"))
        self.reset_note.configure(text="")

    def reset_page(self):
        """Put the defaults back on the page that is showing; Save keeps them, Cancel doesn't."""
        _tab, groups = SETTINGS_TABS[self.nb.index("current")]
        for _title, _col, fields in groups:
            for key, _label, _kind, _hint in fields:
                if key in self.vars:
                    self.vars[key].set(self.defaults.get(key, ""))
        self.say("Defaults put back. Press Save to keep them.")

    def colour_field(self, box, key, label, var):
        """A list of the usual colours, with a swatch that opens the picker."""
        w = ttk.Frame(box)
        default = self.defaults.get(key, "")
        ttk.Combobox(w, textvariable=var, width=19,
                     values=ORIGINAL_COLOURS + ([] if default in ORIGINAL_COLOURS + [""] else [default])).pack(side="left")
        sw = tk.Button(w, width=1, padx=5, pady=0, relief="raised", borderwidth=1,
                       command=lambda: ColourPicker(self, label, var.get(), default, var.set))
        sw.ms_swatch = True
        sw.pack(side="left", padx=(4, 0))
        Tooltip(sw, "Choose from all 255 colours")

        def show(*_a):
            n = colour_number(var.get())
            c = index_hex(n) if n else THEME["field"]
            sw.configure(background=c, activebackground=c, foreground=THEME["fg"], activeforeground=THEME["fg"],
                         text="" if n else "?")
        var.trace_add("write", show)
        show()
        return w

    def add_fields(self, box, fields, current, title=None):
        checks = [k for k, _, kind, _ in fields if kind == "check"]
        for r, (key, label, kind, hint) in enumerate(fields):
            if kind == "note":
                ttk.Label(box, text=label, style="Hint.TLabel", justify="left").grid(
                    row=r, column=0, columnspan=3, sticky="w")
                continue
            if kind == "setall":
                bf = ttk.Frame(box)
                bf.grid(row=r, column=0, columnspan=3, pady=(8, 0), sticky="w")
                ttk.Button(bf, text="Set All", command=lambda c=checks: self.set_all(c, "True")).pack(side="left", padx=2)
                ttk.Button(bf, text="Clear All", command=lambda c=checks: self.set_all(c, "False")).pack(side="left", padx=2)
                continue
            value = current.get(key, SETTINGS_DEFAULTS.get(key, ""))
            var = tk.StringVar(value=value)
            self.vars[key] = var
            if kind == "check":
                ttk.Checkbutton(box, text=label, variable=var, onvalue="True", offvalue="False").grid(
                    row=r, column=0, columnspan=3, sticky="w", pady=1)
                continue
            ttk.Label(box, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
            if kind == "colour":
                w = self.colour_field(box, key, (title + " - " if title else "") + label, var)
            elif kind.startswith("choice:"):
                w = ttk.Combobox(box, textvariable=var, width=23, state="readonly",
                                 values=kind.split(":", 1)[1].split(","))
            else:
                w = ttk.Entry(box, textvariable=var, width=40 if kind == "wide" else 25)
            w.grid(row=r, column=1, sticky="w", pady=2)
            if hint:
                ttk.Label(box, text=hint, style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=6)

    def set_all(self, keys, value):
        for k in keys:
            self.vars[k].set(value)

    def save(self):
        """Write the settings and leave the window open; True when they were saved."""
        values = {k: v.get() for k, v in self.vars.items()}
        for i, (tab, groups) in enumerate(SETTINGS_TABS):
            for title, _col, fields in groups:
                for key, label, kind, _hint in fields:
                    if key.startswith("Loops") and not re.fullmatch(
                            r"\s*(([A-Za-z0-9]+\s+)?\d+(\.\d+)?\s*([,;]\s*([A-Za-z0-9]+\s+)?\d+(\.\d+)?\s*)*)?", values[key]):
                        self.nb.select(i)
                        messagebox.showwarning("Settings", "%s, %s: type loop names and distances, such as "
                                               "X 39, Y 25, Z 12." % (title or tab, label), parent=self)
                        return False
                    if key.startswith("SP") or key in ("SweptPathOutlines", "SweptPathTextHeight", "LoopLaneWidth", "LoopSpeedDepth", "LoopSpeedSpacing"):
                        try:
                            if float(values[key]) < 0:
                                raise ValueError
                        except ValueError:
                            self.nb.select(i)
                            messagebox.showwarning("Settings", "%s, %s: type a number, 0 or more." % (
                                title or tab, label), parent=self)
                            return False
                    if kind == "colour":
                        n = colour_number(values[key])
                        if not n:            # the Lisp would quietly use another colour
                            self.nb.select(i)
                            messagebox.showwarning("Settings", "%s, %s: choose a colour, or type a number from 1 to 255." % (
                                title or tab, label), parent=self)
                            return False
                        values[key] = colour_text(n)
        try:
            write_settings(values)
        except OSError as e:
            messagebox.showwarning("Settings", "Could not save the settings: %s" % e, parent=self)
            return False
        for k, v in values.items():          # a colour typed as 142 now reads (142)
            if self.vars[k].get() != v:
                self.vars[k].set(v)
        self.say("Saved.")
        return True

    def say(self, text):
        """Show a message at the bottom of the window for five seconds."""
        if self.note_timer:
            self.after_cancel(self.note_timer)      # a new message gets its own five seconds
        self.reset_note.configure(text=text)
        self.note_timer = self.after(5000, self.clear_note)

    def clear_note(self):
        self.note_timer = None
        self.reset_note.configure(text="")

    def save_and_close(self):
        if self.save():
            self.destroy()


# --------------------------------------------------------------------------
#  Main window
# --------------------------------------------------------------------------

class Ribbon(tk.Tk):
    def __init__(self, cli, connect):
        super().__init__()
        self.connect = connect
        self.settings = load_ribbon_settings()
        self.theme = tk.StringVar(value=self.settings.get("theme", "dark"))
        apply_style(self, self.theme.get())
        self.last_states = {}
        self.title("Mini Signals")
        try:
            self.iconphoto(True, load_image(os.path.join(ICONS, "SigPri.png"), 32))
        except (tk.TclError, TypeError):
            pass
        self.states = block_states()
        self.status_var = tk.StringVar(value="Connecting to CADCraft on " + connect)
        app_cli = cli_for_app(self.cadcraft_path())
        self.runner = Runner(Bridge(app_cli or cli, connect), self.set_status)
        with open(os.path.join(HERE, "ribbon.json")) as f:
            panels = json.load(f)

        # one thin strip: [menu] [tabs with a single row of icons]; status goes in the title bar
        self.ontop = tk.BooleanVar(value=True)
        self.askstate = tk.BooleanVar(value=True)
        self.attributes("-topmost", True)
        strip = ttk.Frame(self)
        strip.pack(fill="both", expand=True)
        mb = tk.Menubutton(strip, text="\u2630", relief="flat", takefocus=0, padx=4,
                           font=("TkDefaultFont", 12))
        menu = tk.Menu(mb, tearoff=0)
        menu.add_command(label="Start CADCraft", command=self.start_cadcraft)
        menu.add_command(label="CADCraft location...", command=self.choose_location)
        menu.add_separator()
        menu.add_checkbutton(label="Pick type from pictures", variable=self.askstate)
        menu.add_checkbutton(label="Keep on top", variable=self.ontop,
                             command=lambda: self.attributes("-topmost", self.ontop.get()))
        menu.add_separator()
        menu.add_radiobutton(label="Dark theme", value="dark", variable=self.theme, command=self.set_theme)
        menu.add_radiobutton(label="Light theme", value="light", variable=self.theme, command=self.set_theme)
        menu.add_separator()
        menu.add_command(label="Settings...", command=lambda: SettingsDialog(self))
        menu.add_command(label="User Manual", command=self.open_manual)
        menu.add_separator()
        menu.add_command(label="About Mini Signals", command=self.about)
        mb["menu"] = menu
        side = ttk.Frame(strip)     # the menu, and tools for every tab beneath it
        side.pack(side="left", anchor="n", padx=(1, 0), pady=1)
        self.side = side
        mb.pack(in_=side, side="top")
        mb.lift(side)               # made before the frame, so it would sit behind it
        for gb in GENERAL_BUTTONS:
            btn = self.add_button(side, gb, 24, side="top")
            if gb["cmd"] == "MSRepeat":
                self.repeat_tip, self.repeat_help = btn.tip, gb["text"] + "\n" + gb["help"]
        right = ttk.Frame(strip)
        right.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(right, style="TabBar.TFrame")      # tab names on two lines
        bar.pack(side="top", fill="x")
        self.make_find(bar)
        nb = ttk.Notebook(right, padding=0, style="Bare.TNotebook")
        nb.pack(side="top", fill="both", expand=True)
        self.nb = nb
        self.tab_var = tk.IntVar(value=0)
        lines = [ttk.Frame(bar, style="TabBar.TFrame") for _ in range(2)]
        for ln in lines:
            ln.pack(side="top", anchor="w")
        self.entries = Finder.entries(panels, GENERAL_BUTTONS, MENU_BUTTONS)
        self.by_cmd = {e["cmd"].upper(): e for e in self.entries}
        half = (len(panels) + 2) // 2
        for k, panel in enumerate([{"name": FAVOURITES, "rows": []}] + panels):
            name = panel["name"].replace("Miscallaneous", "Miscellaneous")
            ttk.Radiobutton(lines[k >= half], text=name, value=k, variable=self.tab_var,
                            style="Tab.Toolbutton", takefocus=0,
                            command=lambda k=k: self.nb.select(k)).pack(side="left", padx=(0, 1), pady=(0, 1))
            frame = ttk.Frame(nb, padding=1)
            nb.add(frame, text=name)
            if name == FAVOURITES:
                self.fav_tab = frame
                continue
            buttons = [b for row in panel["rows"] for b in row]
            per_row = panel.get("per_row") or len(buttons) or 1
            # one line, or several for big icons; "lines" keeps the panel's own rows
            split = panel["rows"] if panel.get("lines") else [buttons[i:i + per_row] for i in range(0, len(buttons), per_row)]
            for part in split:
                line = ttk.Frame(frame)
                line.pack(side="top", anchor="w")
                for b in part:
                    if b.get("sep"):                        # a gap between groups of buttons
                        ttk.Frame(line, width=8).pack(side="left")
                        continue
                    self.add_button(line, b, panel.get("icon_size", 24))
        self.found_tab = ttk.Frame(nb, padding=1)           # what the find box finds; it has no name on the tab bar
        nb.add(self.found_tab)
        self.show_favourites()
        nb.select(0 if self.favourites() else 1)            # Signals until there are favourites
        # each tab keeps its own height, so the thin tabs stay thin
        nb.bind("<<NotebookTabChanged>>", lambda e: self.tab_changed())
        self.status_var.trace_add("write", lambda *a: self.title("Mini Signals - " + self.status_var.get()))
        self.title("Mini Signals - " + self.status_var.get())
        self.resizable(True, False)
        theme_tk(self)
        self.bind_keys()
        keys.number_pad(self)
        self.runner.on_command = self.show_repeat
        self.runner.after_run = lambda: self.after(300, self.focus_cadcraft)
        if port_open(connect):
            self.runner.submit(self.runner.prepare, "Connected to CADCraft. Mini Signals loaded.")
        else:
            self.status_var.set("CADCraft is not running on %s. Use the \u2630 menu to start CADCraft." % connect)
        self.units_window = None
        self.units_left = set()         # drawings whose units were left as they are
        self.units_waiting = False      # a look at CADCraft is queued or running
        self.after(1500, self.watch_units)

    # --- drawing units (Settings, Other, Units Not Set) -------------------
    UNITS_EVERY = 2000                  # ms between looks at the open drawing

    def watch_units(self):
        """Look at the drawing on show every two seconds, so the units are checked when
        CADCraft starts and when a drawing is opened, made or switched to. Reading them
        this way leaves the running command, the history and Enter to repeat alone."""
        self.after(self.UNITS_EVERY, self.watch_units)
        if self.units_waiting or not self.runner.q.empty():
            return
        self.units_waiting = True
        self.runner.submit(self.read_units, None)

    def read_units(self):
        """On the runner's thread: which drawing is on show, and its units."""
        found = None
        try:
            if get_setting("UnitsCheck", "False").strip().lower() == "true" and port_open(self.connect):
                bridge = self.runner.bridge
                docs = bridge.tool("ui_inspect")["session"]["documents"]
                keys = [d.get("path") or d.get("title") or "" for d in docs]
                units = int(float(bridge.lisp('(getvar "insunits")')["value"]))
                on = next((i for i, d in enumerate(docs) if d.get("active")), None)
                if on is not None and not docs[on].get("blockEditor"):
                    found = (keys, keys[on], docs[on].get("title") or "this drawing",
                             units, docs[on].get("entities") or 0)
        finally:
            self.after(0, lambda: self.show_units(found))

    def show_units(self, found):
        self.units_waiting = False
        w = self.units_window if self.units_window and self.units_window.winfo_exists() else None
        if not found:                       # switched off, or CADCraft is closed
            self.units_left.clear()
            if w:
                w.destroy()
            return
        keys, drawing, title, units, entities = found
        self.units_left &= set(keys)        # a drawing that is closed and opened again is asked about again
        ask = units not in METRIC_UNITS and drawing not in self.units_left
        if w and ask and (w.drawing, w.units) == (drawing, units):
            return
        if w:
            w.destroy()
        self.units_window = UnitsDialog(self, drawing, title, units, entities, self.set_units) if ask else None

    def set_units(self, drawing, units):
        """The answer to the units window: INSUNITS 6 or 4, or None to leave them."""
        self.units_window = None
        self.units_left.add(drawing)        # not asked again while this is on its way
        if units is None:
            return

        def job():
            bridge = self.runner.bridge
            docs = bridge.tool("ui_inspect")["session"]["documents"]
            if not any(d.get("active") and drawing == (d.get("path") or d.get("title")) for d in docs):
                self.after(0, lambda: self.units_left.discard(drawing))
                raise RuntimeError("Another drawing is on show now, so the units were not changed")
            bridge.lisp('(setvar "insunits" %d)' % units)
            self.after(0, lambda: self.units_left.discard(drawing))
        self.runner.submit(job, "Drawing units set to " + UNIT_NAMES[units])

    # --- CADCraft program -----------------------------------------------
    def cadcraft_path(self):
        p = from_setting(self.settings.get("cadcraft"))
        return p if p and os.path.exists(p) else (bundled_cadcraft() or default_cadcraft())

    def choose_location(self):
        cur = self.cadcraft_path()
        p = filebox.open_file(self, "Where is CADCraft?", ("CADCraft", "cadcraft*.exe" if WINDOWS else "cadcraft* CADCraft* *.AppImage"),
                              os.path.dirname(cur) if cur else os.path.expanduser("~"))
        if p:
            self.settings["cadcraft"] = to_setting(p)
            save_ribbon_settings(self.settings)
            c = cli_for_app(p)
            if c:
                self.runner.bridge.cli = c
                self.runner.bridge.close()
                self.runner.bridge.p = None
            self.status_var.set("CADCraft location: " + p)

    def traffic_model(self): self.open_program("TrafficModel", "the Traffic Model")

    def controller_forms(self): self.open_program("ControllerForms", "Controller Forms")

    def open_program(self, folder, name):
        """Open one of the programs that has its own window, or bring it to the front if it is open already."""
        if not hasattr(self, "programs"):
            self.programs = {}
        p = self.programs.get(folder)
        if p and p.poll() is None:
            try:
                p.stdin.write(b"show\n")
                p.stdin.flush()
                return
            except OSError:
                pass                                            # it closed just now: open it again
        prog = os.path.join(ROOT, folder, folder + ".py")
        if not os.path.exists(prog):
            self.set_status("The %s folder is missing from %s" % (folder, ROOT), True)
            return
        try:
            extra = {} if WINDOWS else {"start_new_session": True}
            self.programs[folder] = subprocess.Popen(
                [sys.executable, prog, "--connect", self.connect, "--cli", self.runner.bridge.cli,
                 "--from-ribbon", "--beside=%d,%d" % (self.winfo_rootx() + self.winfo_width() + 10, self.winfo_y())],
                cwd=os.path.dirname(prog), stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, **extra)
        except OSError as e:
            self.set_status("Could not open %s: %s" % (name, e), True)
            return
        self.set_status("Opening %s..." % name, False)

    def stage_model(self):
        """Read the Traffic Model from the drawing and show its stages, to draw as a stage diagram."""
        folder = os.path.join(ROOT, "TrafficModel")
        if not os.path.exists(os.path.join(folder, "stage_diagram.py")):
            self.set_status("The TrafficModel folder is missing from " + ROOT, True)
            return
        if folder not in sys.path:
            sys.path.append(folder)
        import cad
        import model
        bridge = self.runner.bridge

        class Link(cad.Cad):                                    # the Traffic Model's reader over the ribbon's own link
            def tool(self, name, **args): return bridge.tool(name, **args)

        def job():
            bridge.tool("cancel")
            scale, found = Link("", self.connect).read_all()
            m = model.Model(scale)
            m.load(found)
            if not m.kind("junc"):
                raise RuntimeError("There is no Traffic Model on this drawing. Build one with Traffic Model on the Tables and Schedules tab first.")
            self.after(0, lambda: StageModelWindow(self, m, self.settings.get("stage_model"), draw))

        def draw(code, keep):
            self.settings["stage_model"] = keep
            save_ribbon_settings(self.settings)
            self.runner.run_command("MSStageModel", code)
        self.runner.submit(job, "Stages read from the Traffic Model")

    def start_cadcraft(self):
        if port_open(self.connect):
            self.set_status("CADCraft is already running on " + self.connect, False)
            self.runner.submit(self.runner.prepare, "Connected to CADCraft. Mini Signals loaded.")
            return
        app = self.cadcraft_path()
        if not app or not os.path.exists(app):
            messagebox.showwarning("Mini Signals", "Choose where CADCraft is with Location... first.",
                                   parent=self)
            return
        port = self.connect.rsplit(":", 1)[1]
        try:
            extra = ({"creationflags": getattr(subprocess, "DETACHED_PROCESS", 0)} if WINDOWS
                     else {"start_new_session": True})
            subprocess.Popen([app, "--control", port], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, cwd=os.path.expanduser("~"), **extra)
        except OSError as e:
            self.set_status("Could not start CADCraft: %s" % e, True)
            return
        self.set_status("Starting CADCraft with control port %s..." % port, False)

        def wait():
            import time
            for _ in range(120):
                if port_open(self.connect):
                    time.sleep(2)
                    self.runner.submit(self.runner.prepare, "CADCraft started. Mini Signals loaded.")
                    return
                time.sleep(0.5)
            self.set_status("CADCraft did not open its control port %s" % port, True)
        threading.Thread(target=wait, daemon=True).start()

    def fit_height(self):
        """Size the window to the tab on show."""
        try:
            tab = self.nametowidget(self.nb.select())
        except (KeyError, tk.TclError):
            return
        self.update_idletasks()
        tallest = max(self.nametowidget(t).winfo_reqheight() for t in self.nb.tabs())
        extra = self.winfo_reqheight() - tallest      # tab strip, borders and padding
        h = extra + tab.winfo_reqheight()
        w = self.winfo_width() if self.winfo_ismapped() and self.winfo_width() > 1 else self.winfo_reqwidth()
        self.geometry("%dx%d" % (w, max(h, self.side.winfo_reqheight() + 2)))

    def tab_changed(self):
        self.tab_var.set(self.nb.index("current"))
        if self.nb.select() != str(self.found_tab):
            self.leave_find()
        self.after_idle(self.fit_height)

    # --- the find box ----------------------------------------------------
    FOUND_WIDE, FOUND_HIGH = 4, 2

    def make_find(self, bar):
        """A box at the right of the tab names. What is typed there shows matching buttons, with their names, in place of the tab."""
        box = ttk.Frame(bar, style="TabBar.TFrame")
        box.pack(side="right", padx=(8, 3))
        self.find_text = tk.StringVar()
        self.found, self.found_at, self.find_from = [], 0, None
        icon = tk.Label(box, image=load_image(os.path.join(ICONS, "Find.png"), 18), borderwidth=0)
        icon.ms_bar = True
        icon.pack(side="left", padx=(0, 3))
        self.find_box = e = ttk.Entry(box, textvariable=self.find_text, width=16)
        e.pack(side="left")
        # without the window itself in its bindings, what is typed here is not passed on to CADCraft
        e.bindtags((str(e), "TEntry", "all"))
        Tooltip(e, "Find a button: type part of its name, or what it is for. Enter uses the first one, the arrow keys choose another "
                   "and Esc closes. Ctrl+F comes here.")
        Tooltip(icon, "Find a button (Ctrl+F)")
        icon.bind("<Button-1>", lambda _e: self.start_find(), add="+")
        self.find_text.trace_add("write", lambda *_a: self.show_found())
        for key, step in (("<Left>", -1), ("<Right>", 1), ("<Up>", -self.FOUND_WIDE), ("<Down>", self.FOUND_WIDE)):
            e.bind(key, lambda _e, n=step: self.move_found(n))
        for key in ("<Return>", "<KP_Enter>"):
            e.bind(key, lambda _e: self.use_found())
        e.bind("<Escape>", lambda _e: self.end_find())
        for key in ("<Control-f>", "<Control-F>"):
            self.bind(key, lambda _e: self.start_find())

    def start_find(self):
        self.find_box.focus_force()
        self.find_box.selection_range(0, "end")
        return "break"

    def show_found(self):
        text = self.find_text.get().strip()
        if not text:
            return self.back_from_find()
        if self.find_from is None:
            self.find_from = self.nb.index("current")
        every = Finder.find(self.entries, text)
        self.found, self.found_at = every[:self.FOUND_WIDE * self.FOUND_HIGH], 0
        for w in self.found_tab.winfo_children():
            w.destroy()
        self.found_buttons = []
        for i in range(self.FOUND_WIDE):
            self.found_tab.columnconfigure(i, weight=1, uniform="found")
        for i, e in enumerate(self.found):
            btn = self.add_button(self.found_tab, e["button"], 30, side=None)
            name = e["name"] if len(e["name"]) < 58 else e["name"][:56] + "\u2026"
            btn.configure(text=" %s\n %s" % (name, e["tab"]), compound="left", justify="left", anchor="w", wraplength=165, width=195, height=38,
                          font=("TkDefaultFont", 9), highlightthickness=2)
            btn.ms_icon = "found"
            btn.grid(row=i // self.FOUND_WIDE, column=i % self.FOUND_WIDE, sticky="nsew", padx=1, pady=1)
            self.found_buttons.append(btn)
        more = len(every) - len(self.found)
        note = "Nothing found. Try another word." if not every else "%d more: type more to narrow it down." % more if more else ""
        if note:
            ttk.Label(self.found_tab, text=note, style="Hint.TLabel").grid(row=self.FOUND_HIGH, column=0, columnspan=self.FOUND_WIDE, sticky="w", padx=4)
        theme_tk(self.found_tab)
        self.mark_found()
        self.nb.select(self.found_tab)
        self.after_idle(self.fit_height)

    def mark_found(self):
        for i, b in enumerate(self.found_buttons):
            on = i == self.found_at
            b.configure(highlightbackground=THEME["accent"] if on else THEME["bg"], highlightcolor=THEME["accent"] if on else THEME["bg"])

    def move_found(self, n):
        if not self.found:
            return None                                     # nothing to choose: the arrows move in the text
        if 0 <= self.found_at + n < len(self.found):
            self.found_at += n
            self.mark_found()
        return "break"

    def use_found(self):
        if self.found:
            self.found_buttons[self.found_at].invoke()
        return "break"

    def end_find(self):
        """Empty the box, which goes back to the tab that was there, and give the keyboard back to the ribbon."""
        self.find_text.set("")
        self.back_from_find()
        self.leave_find()
        return "break"

    def back_from_find(self):
        k, self.find_from, self.found = self.find_from, None, []
        if k is not None and self.nb.select() == str(self.found_tab):
            self.nb.select(k)

    def leave_find(self):
        """A tab or button was pressed: keys typed next are for CADCraft, not for the box."""
        self.find_from, self.found = None, []
        if self.find_text.get():
            self.find_text.set("")
        try:
            if self.focus_get() is self.find_box:
                self.focus_set()
        except KeyError:                                    # the focus is in a drop-down list
            pass

    # --- favourites ------------------------------------------------------
    def favourites(self):
        """The commands of the favourites, in order, leaving out any that no button has now."""
        return [c for c in self.settings.get("favourites", []) if isinstance(c, str) and c.upper() in self.by_cmd]

    def show_favourites(self):
        for w in self.fav_tab.winfo_children():
            w.destroy()
        fav, line = self.favourites(), None
        for i, c in enumerate(fav):
            if i % 18 == 0:
                line = ttk.Frame(self.fav_tab)
                line.pack(side="top", anchor="w")
            self.add_button(line, self.by_cmd[c.upper()]["button"], 40)
        if not fav:
            ttk.Label(self.fav_tab, text="Nothing here yet. Right-click a button on any tab, or one the find box shows, and choose "
                                         "Add to Favourites.", style="Hint.TLabel", padding=(6, 8)).pack(side="left")
        theme_tk(self.fav_tab)
        self.after_idle(self.fit_height)

    def set_favourites(self, fav):
        self.settings["favourites"] = fav
        save_ribbon_settings(self.settings)
        self.show_favourites()

    def button_menu(self, e, cmd):
        """Right-click on a button: put it in the favourites, take it out or move it."""
        fav = self.favourites()
        at = next((i for i, c in enumerate(fav) if c.upper() == cmd.upper()), None)
        m = tk.Menu(self, tearoff=0)

        def move(to):
            rest = fav[:at] + fav[at + 1:]
            self.set_favourites(rest[:to] + [cmd] + rest[to:])
        if at is None:
            m.add_command(label="Add to Favourites", command=lambda: self.set_favourites(fav + [cmd]))
        else:
            if str(e.widget).startswith(str(self.fav_tab)) and len(fav) > 1:
                m.add_command(label="Move left", command=lambda: move(at - 1), state="normal" if at else "disabled")
                m.add_command(label="Move right", command=lambda: move(at + 1), state="normal" if at < len(fav) - 1 else "disabled")
                m.add_separator()
            m.add_command(label="Remove from Favourites", command=lambda: self.set_favourites(fav[:at] + fav[at + 1:]))
        theme_tk(m)
        self.fav_menu = m                                   # kept, or Python lets it go while it is open
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def add_button(self, parent, b, size=24, side="left"):
        cmd = (b.get("cmd") or "").replace("^C^C", "").lstrip("_")
        img = load_image(os.path.join(ICONS, b.get("icon") or ""), size)
        text = b.get("text") or cmd
        if not cmd:   # the original ribbon's empty spacer
            ttk.Frame(parent, width=8, height=size).pack(side="left")
            return
        btn = tk.Button(parent, image=img, text="" if img else text[:10], relief="flat",
                        borderwidth=1, padx=1, pady=1, state="normal" if cmd else "disabled",
                        takefocus=0,
                        command=(lambda: self.choose(b)) if b.get("options") else (lambda: self.click(cmd)))
        btn.ms_icon = "white" if b.get("dark") else "normal"   # white icons sit on a dark tile
        btn.image = img
        if side:
            btn.pack(side=side, padx=0, pady=0)
        for right in ("<Button-3>",) + (("<Button-2>",) if sys.platform == "darwin" else ()):
            btn.bind(right, lambda e: self.button_menu(e, cmd))
        if cmd:
            tip = text + ("\n" + b["help"] if b.get("help") and b["help"] != text else "") + \
                  "\nCommand: " + cmd
            btn.tip = Tooltip(btn, tip)
        return btn

    # --- keyboard: the ribbon has the keyboard after a click, so pass keys on --
    def bind_keys(self):
        self.typed = ""
        for k in ("<Return>", "<KP_Enter>", "<space>"):
            self.bind(k, lambda e: self.key_enter())
        self.bind("<Escape>", lambda e: self.key_escape())
        self.bind("<BackSpace>", lambda e: self.key_back())
        self.bind("<Key>", self.key_char, add="+")

    def key_char(self, e):
        if e.char and e.char.isprintable() and e.char != " " and e.keysym not in ("Return", "KP_Enter"):
            self.typed += e.char
            self.status_var.set("Typing for CADCraft: " + self.typed + "  (Enter to send)")

    def key_back(self):
        self.typed = self.typed[:-1]
        self.status_var.set("Typing for CADCraft: " + self.typed)

    def key_enter(self):
        text, self.typed = self.typed, ""
        self.runner.send_line(text)
        return "break"

    def key_escape(self):
        self.typed = ""
        self.runner.cancel()

    def focus_cadcraft(self):
        """Give the keyboard back to the CADCraft window (on Linux through wmctrl)."""
        if not WINDOWS:
            try:
                out = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True, timeout=3).stdout
                for line in out.splitlines():
                    parts = line.split(None, 3)
                    title = parts[3] if len(parts) > 3 else ""
                    if title == "CADCraft" or title.startswith("CADCraft ") or title.endswith("- CADCraft"):
                        subprocess.run(["wmctrl", "-i", "-a", parts[0]], timeout=3)
                        break
            except Exception:
                pass                     # no wmctrl: the user clicks into CADCraft
            return
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            found = []

            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def each(hwnd, _):
                if user32.IsWindowVisible(hwnd):
                    n = user32.GetWindowTextLengthW(hwnd)
                    buf = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(hwnd, buf, n + 1)
                    if buf.value.startswith("CADCraft") or buf.value.endswith("- CADCraft"):
                        found.append(hwnd)
                        return False
                return True
            user32.EnumWindows(each, 0)
            if found:
                hwnd = found[0]
                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, 9)                      # SW_RESTORE
                # Windows only lets the foreground program hand over the keyboard:
                # a tap of Alt and sharing input with the current foreground window
                # lift that, so this works even when the ribbon is not in front
                user32.keybd_event(0x12, 0, 0, 0)
                user32.keybd_event(0x12, 0, 2, 0)
                kernel32 = ctypes.windll.kernel32
                fg = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
                me = kernel32.GetCurrentThreadId()
                attached = fg and fg != me and user32.AttachThreadInput(me, fg, True)
                try:
                    user32.BringWindowToTop(hwnd)
                    user32.SetForegroundWindow(hwnd)
                finally:
                    if attached:
                        user32.AttachThreadInput(me, fg, False)
        except Exception:
            pass

    def set_theme(self):
        apply_style(self, self.theme.get())
        theme_tk(self)                      # the ribbon and any open dialogs
        self.settings["theme"] = self.theme.get()
        save_ribbon_settings(self.settings)

    def set_status(self, msg, error):
        def upd():
            self.status_var.set(("ERROR: " if error else "") + msg)
        self.after(0, upd)

    # --- buttons ---------------------------------------------------------
    def choose(self, b):
        """A button with options opens a window of them; the chosen one is run."""
        OptionPicker(self, b.get("text") or "Choose", b["options"],
                     lambda o: self.click((o.get("cmd") or "").replace("^C^C", "").lstrip("_")))

    def edit_title_block(self):
        """Edit the entries (attributes) of a drawing frame: the one on the layout
        tab that is open, else the drawing's only frame, else the one you choose.
        A frame on another tab is shown first (its entries can only be read there)."""
        bridge = self.runner.bridge
        find = ('(progn (setq ss (ssget "_X" (list (cons 0 "INSERT") (cons 2 "MS Frame*"))) out nil i 0)'
                ' (if ss (repeat (sslength ss) (setq e (entget (ssname ss i)) i (1+ i))'
                ' (setq out (cons (list (cdr (assoc 5 e)) (cdr (assoc 2 e)) (cdr (assoc 410 e))) out))))'
                ' (list (getvar "ctab") (reverse out)))')

        def find_frames():
            v = str(bridge.lisp(find).get("value") or "")
            m_ = re.match(r'\("([^"]*)"', v)
            ctab = m_.group(1) if m_ else ""
            frames = re.findall(r'\("([^"]*)" "([^"]*)" "([^"]*)"\)', v)
            self.after(0, lambda: choose(frames, ctab))

        def choose(frames, ctab):
            if not frames:
                messagebox.showinfo("Edit Title Block", "This drawing has no Mini Signals drawing frame yet.\n\n"
                                    "Use Drawing Template to add a layout with one.", parent=self)
                return
            here = [f for f in frames if f[2].upper() == ctab.upper()]
            if here or len(frames) == 1:
                read((here or frames)[0], ctab)
            else:
                FramePicker(self, frames, lambda f: read(f, ctab))

        def read(frame, ctab):
            handle, block, layout = frame

            def job():
                if layout.upper() != ctab.upper():
                    bridge.tool("cancel")
                    bridge.tool("execute", command="layout.set", params={"name": layout})
                q = bridge.tool("query_entities", type="insert", limit=5000)
                fr = next((e for e in q.get("entities", []) if e.get("handle", "").upper() == handle.upper()), None)
                self.after(0, lambda: show(fr, layout))
            self.runner.submit(job, "Read the title block on " + layout)

        def show(fr, layout):
            if not fr:
                messagebox.showwarning("Edit Title Block", "Could not read the frame on " + layout, parent=self)
                return
            values = {a["tag"].upper(): a["text"]["value"] for a in fr["geometry"].get("attribs", [])}
            fields = [f for f in TITLE_FIELDS + FRAME_ONLY_FIELDS if f[0] in values]
            TitleBlockDialog(self, "Edit Title Block - %s" % layout, values,
                             lambda _size, v: save(fr["handle"], v), "Update", fields=fields)

        def save(handle, values):
            def job():
                bridge.tool("cancel")
                bridge.tool("execute", command="attedit", params={"handle": handle, "values": values})
            self.runner.submit(job, "Title block updated")

        self.runner.submit(find_frames, "Looking for the drawing frame")

    def about(self):
        """The version, and the CADCraft it was tested with; CADCraft is not needed."""
        ver = "1.0"
        try:
            with open(LSP, encoding="utf-8", errors="replace") as f:
                m = re.search(r'\(setq \*MS-VERSION\* "([^"]*)"\)', f.read())
            ver = m.group(1) if m else ver
        except OSError:
            pass
        messagebox.showinfo("About Mini Signals",
                            "Mini Signals %s by Deakin Enterprises\n\n"
                            "Tested with CADCraft %s" % (ver, TESTED_CADCRAFT), parent=self)

    def open_manual(self):
        """Open the user manual in the computer's own PDF viewer; CADCraft is not needed."""
        if not os.path.exists(MANUAL):
            messagebox.showwarning("User Manual", "The user manual is missing:\n" + MANUAL, parent=self)
            return
        try:
            if WINDOWS:
                os.startfile(MANUAL)
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", MANUAL],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            messagebox.showwarning("User Manual", "Could not open the user manual: %s\n\n%s" % (e, MANUAL), parent=self)
            return
        self.set_status("Opened the user manual", False)

    def repeat(self):
        """Run the last Mini Signals command again, with what was chosen for it. Buttons that only open a window do not count."""
        if self.runner.last:
            self.runner.run_command(*self.runner.last)
        else:
            self.set_status("There is no Mini Signals command to repeat yet", False)

    def show_repeat(self):
        """The Repeat button's tip says what it will run."""
        cmd = self.runner.last[0]
        u = cmd.upper()
        e = self.by_cmd.get({"MSTIMINGSTEXT": "MSTIMINGS"}.get(u, u))
        name = {"MSSIGNINSERT": "the same sign from the Sign Builder", "MSSIGNREPLACE": "replace another sign with the same one"}.get(u)
        self.repeat_tip.text = "%s\nNext: %s" % (self.repeat_help, name or (e["name"] if e else cmd))

    U64_SAME = {"MPRI", "MSEC", "MHIGHLEVEL", "MPED", "MLLCS", "VLOUVER", "HLOUVER", "BOXSIGN", "MPBU", "MCAM", "MBRACKET"}

    def click(self, cmd):
        if self.find_text.get():
            self.end_find()
        self.leave_find()
        u = cmd.upper()
        if u == "MSREPEAT":
            self.repeat()
            return
        if u.startswith("U64") and u[3:] in self.U64_SAME:      # the Signals tab's own window, then the Urban 64 command
            u = u[3:]
        if u == "MSSTANDARDS":
            StandardsDialog(self, lambda path: self.runner.run_command(
                "MSstandards", "(setq *MS-STD-FILE* %s)" % lisp_str(path)))
        elif u == "BOXSIGN":
            BoxSignDialog(self, lambda plates: self.runner.run_command(
                cmd, "(setq *MS-BOXSIGN* (list %s))" %
                " ".join(lisp_str(p) if p else "nil" for p in plates)))
        elif u in ("MSLAYOUT", "OPN"):
            tb = self.settings.get("titleblock", {})

            def go_layout(size, values):
                self.settings["layout_size"] = size
                self.settings["titleblock"] = values
                save_ribbon_settings(self.settings)
                self.runner.run_command("MSLayout", "(setq *MS-LAYOUT-SIZE* %s *MS-LAYOUT-ATTS* (list %s))" % (
                    lisp_str(size), " ".join("(cons %s %s)" % (lisp_str(k), lisp_str(v))
                                             for k, v in values.items())))
            def edit_frame(size):
                path = os.path.join(ROOT, "Frames", frame_file(size) + ".dwg")
                if not os.path.exists(path):
                    messagebox.showwarning("Edit Frame", "The frame drawing is missing:\n" + path, parent=self)
                    return
                self.runner.submit(lambda: self.runner.bridge.tool("execute", command="open",
                                                                   params={"path": path}),
                                   "Opened %s.dwg - edit it and save; new layouts will use it" % frame_file(size))
            TitleBlockDialog(self, "Drawing Template", tb, go_layout, "Create layout",
                             size=self.settings.get("layout_size", "A3"), on_edit_frame=edit_frame,
                             on_edit_existing=self.edit_title_block)
        elif u == "MSUPDATETABLE":
            self.runner.run_command(cmd, keep_tables=True)
        elif u == "MSSTAGEMODEL":
            self.stage_model()
        elif u == "MSSTAGESTOP":     # arrows selected first are changed straight away
            self.runner.run_command(cmd, keep_type="Insert")
        elif u == "MSTITLEBLOCK":
            self.edit_title_block()
        elif u == "MINISIGSETTINGS":
            SettingsDialog(self)
        elif u == "MSMANUAL":
            self.open_manual()
        elif u == "MSINFORMATION":
            messagebox.showinfo("Mini Signals", "Mini Signals %s\nby Deakin Enterprises\n\n"
                                "Ported to CADCraft.\nSettings: %s" % (VERSION, XML), parent=self)
        elif u in ("MPHP", "MPHS") and self.askstate.get():
            head = "Mpri" if u == "MPHP" else "Msec"

            def go(pole, hd):
                self.last_states.update({"Mpole": pole, head: hd})
                self.runner.run_command(cmd, "(setq *MS-NEXT-STATES* (list (cons \"Mpole\" %s) (cons \"%s\" %s)))"
                                        % (lisp_str(pole), head, lisp_str(hd)))
            PoleHeadPicker(self, head, self.states, self.last_states, go)
        elif u == "MHIGHLEVEL" and self.askstate.get():
            def go_hl(c):
                self.last_states["MHighLevel"] = c
                self.runner.run_command(cmd, '(setq *MS-HIGHLEVEL* "MATCH")' if c == "MATCH" else
                                        "(setq *MS-HIGHLEVEL* (cons \"%s\" %s))" % (c[0], lisp_str(c[1])))
            HighLevelPicker(self, self.states, self.last_states.get("MHighLevel"), go_hl)
        elif u in ("MSCROSSING", "MSFULLCROSSING", "MSZEBRA") and self.askstate.get():
            def go_cr(r, cmd=cmd, u=u):
                self.last_states[u] = r
                self.runner.run_command(cmd, "(setq *MS-CR-OPTS* %s)" % lisp_alist(r))
            CrossingPicker(self, {"MSCROSSING": "signal", "MSFULLCROSSING": "full", "MSZEBRA": "zebra"}[u],
                           self.last_states.get(u), go_cr)
        elif u == "MSSIGNBUILDER":
            SignBuilderWindow(self)
        elif u in ("MSSIGNFLAG", "MSSIGNSTACK", "MSSIGNLANE", "MSSIGNCONFIRM", "MSSIGNMAP", "MSSIGNGANTRY",
                   "MSSIGNDIVERSION"):
            SignBuilderWindow(self, {"MSSIGNFLAG": "flag", "MSSIGNSTACK": "stack", "MSSIGNLANE": "lane",
                                     "MSSIGNCONFIRM": "confirm", "MSSIGNMAP": "map", "MSSIGNGANTRY": "gantry",
                                     "MSSIGNDIVERSION": "diversion"}[u])
        elif u == "MSSIGNSAVED":
            SavedSignsWindow(self)
        elif u == "MSASL" and self.askstate.get():
            def go_asl(r):
                self.last_states["ASL"] = r
                self.runner.run_command(cmd, "(setq *MS-ASL-OPTS* %s)" % lisp_alist(r))
            ASLPicker(self, self.last_states.get("ASL"), go_asl)
        elif u == "MSZIGZAG" and self.askstate.get():
            def go_zz(r):
                self.last_states["ZigZag"] = r
                self.runner.run_command(cmd, "(setq *MS-ZZ-OPTS* (list %s %s %s %s))" % (
                    lisp_str(r[0]), r[1] if r[1] else "nil", lisp_str(r[2]), lisp_str(r[3])))
            ZigZagPicker(self, self.last_states.get("ZigZag"), go_zz)
        elif u == "MSBASEMAP":
            w = getattr(self, "base_map", None)
            if w and w.winfo_exists():
                w.deiconify()
                w.lift()
                w.entry.focus_force()
            else:
                self.base_map = BaseMapWindow(self)
        elif u == "MSDRAWINGCHECK":
            DrawingCheckWindow(self)
        elif u == "MSTRAFFICMODEL":
            self.traffic_model()
        elif u == "MSCONTROLLERFORMS":
            self.controller_forms()
        elif u in ("MSQUANTITIES", "U64MSQUANTITIES"):
            QuantitiesWindow(self, u.startswith("U64"))
        elif u == "MSTABLECSV":
            TableExportWindow(self)
        elif u == "MSAUTOLOOPS":
            def go_al(r):
                self.last_states["AutoLoops"] = r
                self.runner.run_command(cmd, "(setq *MS-AL-OPTS* %s)" % lisp_alist(r))
            AutoLoopsPicker(self, self.last_states.get("AutoLoops"), go_al)
        elif u == "MSLOOPTABLE":
            def go_lp(r):
                self.last_states["LoopTable"] = r
                self.runner.run_command(cmd, "(setq *MS-LP-OPTS* %s)" % lisp_alist(r))
            LoopTablePicker(self, self.last_states.get("LoopTable"), go_lp)
        elif u == "MSSTREETWORKS":
            def go_sw(r):
                self.last_states["StreetWorks"] = r
                self.runner.run_command(cmd, "(setq *MS-SW-OPTS* %s)" % lisp_alist(r))
            StreetWorksPicker(self, self.last_states.get("StreetWorks"), go_sw)
        elif u == "MSDUALWORKS":
            def go_dw(r):
                self.last_states["DualWorks"] = r
                self.runner.run_command(cmd, "(setq *MS-SW-OPTS* %s)" % lisp_alist(r))
            DualWorksPicker(self, self.last_states.get("DualWorks"), go_dw)
        elif u == "MSSHUTTLEWORKS":
            def go_sh(r):
                self.last_states["ShuttleWorks"] = r
                self.runner.run_command(cmd, "(setq *MS-SW-OPTS* %s)" % lisp_alist(r))
            ShuttleWorksPicker(self, self.last_states.get("ShuttleWorks"), go_sh)
        elif u == "MSFOOTWAYWORKS":
            def go_fw(r):
                self.last_states["FootwayWorks"] = r
                self.runner.run_command(cmd, "(setq *MS-SW-OPTS* %s)" % lisp_alist(r))
            FootwayWorksPicker(self, self.last_states.get("FootwayWorks"), go_fw)
        elif u == "MSTIMINGS":
            def go_tm(st, txt):
                self.last_states["Timings"] = st
                self.runner.run_command("MSTimingsText", "(setq *MS-TM-TEXT* (list %s))" %
                                        " ".join(lisp_str(t) for t in txt))
            TimingsWindow(self, self.last_states.get("Timings"), go_tm)
        elif u == "MSSHUTTLE":
            def go_s2(r):
                self.last_states["Shuttle"] = r
                self.runner.run_command(cmd, "(setq *MS-SW-OPTS* %s)" % lisp_alist(r))
            PlainShuttlePicker(self, self.last_states.get("Shuttle"), go_s2)
        elif u == "MSPEDCROSSING":
            def go_pc(r):
                self.last_states["PedCrossing"] = r
                self.runner.run_command(cmd, "(setq *MS-SW-OPTS* %s)" % lisp_alist(r))
            PedCrossingPicker(self, self.last_states.get("PedCrossing"), go_pc)
        elif u == "MSSWEPTPATH" and self.askstate.get():
            def go_sp(r):
                self.last_states["SweptPath"] = r
                self.runner.run_command(cmd, "(setq *MS-SP-OPTS* %s)" % lisp_alist(r))
            SweptPathPicker(self, self.last_states.get("SweptPath"), go_sp)
        elif u in STATE_BLOCKS and self.askstate.get() and \
                len(self.states.get(STATE_BLOCKS[u], {}).get("states", [])) > 1:
            base = STATE_BLOCKS[u]
            def go1(s):
                self.last_states[base] = s
                self.runner.run_command(cmd, "(setq *MS-NEXT-STATE* %s)" % lisp_str(s))
            StatePicker(self, base, self.states[base]["states"], go1)
        else:
            self.runner.run_command(cmd)


def main():
    ap = argparse.ArgumentParser(description="Mini Signals ribbon for CADCraft")
    ap.add_argument("--connect", default=os.environ.get("CADCRAFT_CONTROL", "127.0.0.1:7979"))
    ap.add_argument("--cli", default=next((c for c in DEFAULT_CLI if c and os.path.exists(c)), "cadcraft-cli"))
    a = ap.parse_args()
    Ribbon(a.cli, a.connect).mainloop()


if __name__ == "__main__":
    main()
