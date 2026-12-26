"""Tests the window for opening and saving, with stand-ins for the desktop's own: python3 Tools/test_filebox.py (it needs a display, Linux)"""
import os
import stat
import sys
import tempfile
import tkinter as tk

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import filebox as F

root = tk.Tk()
root.update()
with tempfile.TemporaryDirectory() as t:
    log, answer = os.path.join(t, "log"), os.path.join(t, "answer")
    work, other = os.path.join(t, "Site é & co"), os.path.join(t, "other")
    for d in (work, other, os.path.join(t, "bin")):
        os.mkdir(d)
    def tool(name):
        p = os.path.join(t, "bin", name)
        with open(p, "w") as f:
            f.write('#!/bin/sh\necho "%s" > "%s"\nfor a; do printf "%%s\\n" "$a" >> "%s"; done\n/bin/sleep 0.1\n[ -s "%s" ] || exit 1\n/bin/cat "%s"\n'
                    % (name, log, log, answer, answer))
        os.chmod(p, stat.S_IRWXU)
    def says(p):
        with open(answer, "w") as f:
            f.write(p and p + "\n")
    def asked():
        with open(log) as f:
            return f.read().splitlines()
    os.environ["PATH"], os.environ["XDG_CURRENT_DESKTOP"] = os.path.join(t, "bin"), "X-Cinnamon"
    tool("zenity")
    # saving: the ending, a name that is allowed, and where it starts the next time
    says(os.path.join(other, "a.b"))
    assert F.save_file(root, "Save", F.PDF, 'Plan: "1/2"', work) == os.path.join(other, "a.b.pdf")
    a = asked()
    assert a[0] == "zenity" and "--save" in a and "--confirm-overwrite" in a and "--filename=" + os.path.join(work, "Plan- -1-2-.pdf") in a, a
    assert "--file-filter=PDF files | *.pdf *.PDF" in a and "--file-filter=All files | *" in a, a
    says("")
    assert F.save_file(root, "Save", F.PDF, "x.PDF", work) == "" and "--filename=" + os.path.join(other, "x.PDF") in asked(), asked()
    assert F.save_file(root, "Save", F.CSV, "x", work) == "" and "--filename=" + os.path.join(work, "x.csv") in asked()
    # the ending makes it a file that is there: it asks, and No goes back
    open(os.path.join(other, "c.csv"), "w").close()
    said = iter([False, True])
    F.messagebox.askyesno = lambda *a, **k: next(said)
    says(os.path.join(other, "c"))
    assert F.save_file(root, "Save", F.CSV, "x", work) == os.path.join(other, "c.csv") and next(said, None) is None
    # opening, folders, a folder that has gone, and letters of every kind
    says(os.path.join(work, "in é.csv"))
    assert F.open_file(root, "Open", F.CSV, work) == os.path.join(work, "in é.csv") and "--save" not in asked()
    says(work)
    assert F.choose_folder(root, "Folder", os.path.join(t, "gone")) == work
    assert "--directory" in asked() and "--filename=" + F.documents() + os.sep in asked(), asked()
    # KDE has its own
    tool("kdialog")
    os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
    says(os.path.join(work, "k.xlsx"))
    assert F.save_file(root, "Save", F.EXCEL, "k", work) == os.path.join(work, "k.xlsx")
    a = asked()
    assert a[0] == "kdialog" and a[-4:] == ["--getsavefilename", os.path.join(work, "k.xlsx"), "*.xlsx *.XLSX|Excel workbooks", "*|All files"], a
    # neither: Tk's
    for n in ("zenity", "kdialog"):
        os.remove(os.path.join(t, "bin", n))
    F.filedialog.askopenfilename = lambda **k: k["initialdir"] + "/tk.csv"
    assert F.open_file(root, "Open", F.CSV, other) == os.path.join(other, "tk.csv")
    # the keyboard and mouse are given back, and closing the program meanwhile does no harm
    assert root.grab_current() is None
    tool("zenity")
    says("")
    top = tk.Toplevel(root)
    top.update()
    top.after(30, top.destroy)
    assert F.open_file(top, "Open", F.CSV, work) == ""
root.destroy()
print("opening and saving: right")
