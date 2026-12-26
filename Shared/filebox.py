"""The window for opening and saving files, the same in every Mini Signals program.

It is the computer's own, with Home, Desktop, Documents, drives and bookmarks down the side: the one CADCraft
opens too. Windows and macOS give theirs to Tk. On Linux Tk has only a plain one, so this asks the desktop
for its own through zenity (Cinnamon, GNOME, Xfce, MATE) or kdialog (KDE), and uses Tk's if there is neither.

Each function returns a path, or "" if it was cancelled.
"""
import ctypes
import ctypes.util
import os
import re
import shutil
import subprocess
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox

ALL = ("All files", "*")
CSV, PDF, EXCEL, VIDEO = ("CSV files", "*.csv"), ("PDF files", "*.pdf"), ("Excel workbooks", "*.xlsx"), ("MP4 videos", "*.mp4")
last = {}                                                      # {(kind of file, where it was to start): where the last one was}


def clean(name):
    """A name that every computer allows for a file."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .") or "Untitled"


def documents():
    """The Documents folder, or home."""
    home = os.path.expanduser("~")
    try:
        with open(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs"), encoding="utf-8") as f:
            d = re.search(r'^XDG_DOCUMENTS_DIR="(.*)"', f.read(), re.M)
        if d and os.path.isdir(d[1].replace("$HOME", home)):
            return d[1].replace("$HOME", home)
    except OSError:
        pass
    d = os.path.join(home, "Documents")
    return d if os.path.isdir(d) else home


def start(kind, folder):
    """Where to open: where the last file of this kind went, then the folder asked for, then Documents."""
    for d in (last.get((kind, folder)), folder):
        if d and os.path.isdir(d):
            return os.path.abspath(d)
    return documents()


def open_file(parent, title, kind=ALL, folder=""):
    """Choose a file that is there. kind: (name, patterns), such as CSV."""
    at = start(kind, folder)
    p = system(parent, title, "open", kind, at + os.sep)
    if p is None:
        p = filedialog.askopenfilename(parent=parent, title=title, initialdir=at, filetypes=kinds(kind))
    return done(p, kind, folder)


def save_file(parent, title, kind, name, folder=""):
    """Choose where to save. The name gets the kind's ending if it is left off, and it asks before replacing a file."""
    at, end = start(kind, folder), kind[1].lstrip("*").split()[0]
    name = clean(name)
    name += "" if name.lower().endswith(end) else end
    while True:
        p = system(parent, title, "save", kind, os.path.join(at, name))
        if p is None:
            p = filedialog.asksaveasfilename(parent=parent, title=title, initialdir=at, initialfile=name, defaultextension=end, filetypes=kinds(kind))
        elif p and not p.lower().endswith(end):
            p += end                                           # so the window has not asked about this one
            if os.path.exists(p) and not messagebox.askyesno(title, "%s is there already. Replace it?" % os.path.basename(p), icon="warning", parent=parent):
                at, name = os.path.split(p)
                continue
        return done(p, kind, folder)


def choose_folder(parent, title, folder=""):
    at = start("folder", folder)
    p = system(parent, title, "folder", None, at + os.sep)
    if p is None:
        p = filedialog.askdirectory(parent=parent, title=title, initialdir=at)
    p = os.path.normpath(p) if p else ""
    if p:
        last["folder", folder] = p
    return p


# ---- inside -------------------------------------------------------------------
def kinds(kind): return [kind] if kind == ALL else [kind, ALL]


def done(p, kind, folder):
    if not p:
        return ""
    p = os.path.normpath(p)
    last[kind, folder] = os.path.dirname(p)
    return p


def system(parent, title, what, kind, at):
    """The desktop's own window: a path, "" if cancelled, or None if there is none to use."""
    if os.name == "nt" or sys.platform == "darwin":
        return None
    top = parent.winfo_toplevel()
    kde = "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    for tool in ("kdialog", "zenity") if kde else ("zenity", "kdialog"):
        exe = shutil.which(tool)
        if not exe:
            continue
        code, out = wait(top, [exe] + (zenity if tool == "zenity" else kdialog)(title, what, kind, at))
        if code in (0, 1):
            return out if code == 0 else ""
    return None


def both(patterns):
    """*.csv as *.csv *.CSV: names are not always in small letters."""
    return " ".join(dict.fromkeys(q for p in patterns.split() for q in (p, p.upper() if p.startswith("*.") else p)))


def zenity(title, what, kind, at):
    a = ["--file-selection", "--title=" + title, "--filename=" + at]
    a += {"open": [], "save": ["--save", "--confirm-overwrite"], "folder": ["--directory"]}[what]
    return a + ["--file-filter=%s | %s" % (n, both(p)) for n, p in (kinds(kind) if kind else [])]


def kdialog(title, what, kind, at):
    a = ["--title", title, {"open": "--getopenfilename", "save": "--getsavefilename", "folder": "--getexistingdirectory"}[what], at]
    return a + (["\n".join("%s|%s" % (both(p), n) for n, p in kinds(kind))] if kind else [])


def wait(top, command):
    """Run the window's program while this one goes on drawing itself but takes no clicks: (how it ended, what it said)."""
    try:
        p = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return -1, ""
    had, block, helper = None, None, None
    try:                                                       # in a program of its own, as a slip with X would end this one
        helper = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), str(p.pid), str(top.winfo_id())],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, tk.TclError):
        pass
    try:
        had = top.grab_current()
        block = tk.Frame(top, width=1, height=1)
        block.place(x=0, y=0, width=1, height=1)
        block.update_idletasks()
        block.grab_set()
    except (tk.TclError, KeyError):
        pass
    try:
        while p.poll() is None:
            top.update()
            time.sleep(0.02)
            if not top.winfo_exists():
                raise tk.TclError
        out = p.stdout.read().decode("utf-8", "surrogateescape")
        return p.returncode, out[:-1] if out.endswith("\n") else out
    except tk.TclError:                                        # the program was closed meanwhile
        p.terminate()
        return 1, ""
    finally:
        p.stdout.close()
        if helper:
            helper.kill()
            helper.wait()
        try:
            if block:
                block.grab_release()
                block.destroy()
            if had:
                had.grab_set()
        except tk.TclError:
            pass


def in_front(pid, inner):
    """Put the window that a program opens in front of one of Tk's, even one that is always on top, and keep it there."""
    L = ctypes.c_ulong
    x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    x.XOpenDisplay.restype, x.XDefaultRootWindow.restype, x.XInternAtom.restype = ctypes.c_void_p, L, L
    d = ctypes.c_void_p(x.XOpenDisplay(None))
    if not d:
        return
    top = L(x.XDefaultRootWindow(d))
    def atom(n): return x.XInternAtom(d, n.encode(), 0)
    def values(w, name):
        kind, form, n, more, got = L(), ctypes.c_int(), L(), L(), ctypes.POINTER(L)()
        x.XGetWindowProperty(d, L(w), L(atom(name)), ctypes.c_long(0), ctypes.c_long(4096), 0, L(0), ctypes.byref(kind), ctypes.byref(form),
                             ctypes.byref(n), ctypes.byref(more), ctypes.byref(got))
        out = [got[i] for i in range(n.value)] if form.value == 32 else []
        if got:
            x.XFree(got)
        return out
    class Message(ctypes.Structure):
        _fields_ = [("type", ctypes.c_int), ("serial", L), ("sent", ctypes.c_int), ("display", ctypes.c_void_p), ("window", L),
                    ("kind", L), ("format", ctypes.c_int), ("data", ctypes.c_long * 5), ("rest", ctypes.c_char * 192)]
    def tell(w, name, *data):
        m = Message(type=33, window=w, kind=atom(name), format=32, data=(ctypes.c_long * 5)(*data))
        x.XSendEvent(d, top, 0, ctypes.c_long(0x180000), ctypes.byref(m))
    # what the desktop knows Tk's window by is the one around it
    root, up, n, kids = L(), L(), ctypes.c_uint(), ctypes.POINTER(L)()
    x.XQueryTree(d, L(inner), ctypes.byref(root), ctypes.byref(up), ctypes.byref(kids), ctypes.byref(n))
    end = time.time() + 15
    while time.time() < end:
        for w in values(top.value, "_NET_CLIENT_LIST"):
            if values(w, "_NET_WM_PID") == [pid]:
                if up.value and up.value != root.value:
                    x.XSetTransientForHint(d, L(w), up)
                tell(w, "_NET_WM_STATE", 1, atom("_NET_WM_STATE_ABOVE"), 0, 2, 0)
                tell(w, "_NET_ACTIVE_WINDOW", 2, 0, 0, 0, 0)
                x.XSync(d, 0)
                return
        time.sleep(0.03)


if __name__ == "__main__":
    in_front(int(sys.argv[1]), int(sys.argv[2]))
