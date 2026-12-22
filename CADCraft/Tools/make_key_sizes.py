#!/usr/bin/env python3
"""Measure the Key Builder's symbols and write them into MiniSignals.lsp.

CADCraft's Lisp can't ask for an object's size, so the size of each block the
key can show is kept in *ms-key-box*. Run this again after changing one of
those blocks, or after adding an item to *ms-key-sections*.
"""
import os
import re

from make_signs import CC, ROOT

LSP = os.path.join(ROOT, "CADCraft", "MiniSignals.lsp")
A, B = ";; <key sizes: made by Tools/make_key_sizes.py>", ";; </key sizes>"


def strings(t):
    return re.findall(r'"([^"]*)"', t or "")


def main():
    c = CC()
    c.tool("new_drawing", metric=True)

    def lisp(code):
        r = c.ex("lisp", code=code)
        if r.get("error"):
            raise RuntimeError(r["error"])
        return r.get("value")
    lisp('(setvar "insunits" 6) (setq *MS-ROOT* "%s/") (load (strcat *MS-ROOT* "CADCraft/MiniSignals.lsp")) (T_Signals) "ok"'
         % ROOT.replace("\\", "/").rstrip("/"))
    items = lisp("""(apply 'append (mapcar '(lambda (s) (apply 'append (mapcar '(lambda (i)
        (if (> (length i) 4) (list (nth 0 i) (nth 1 i) (cond ((ms-states (nth 1 i)) (nth 6 i)) (T "")) (if (listp (nth 6 i)) (if (nth 6 i) (car (nth 6 i)) "") ""))))
        (nth 3 s)))) *ms-key-sections*))""")
    v = strings(items)
    out = []
    for cat, base, state, att in zip(*[iter(v)] * 4):
        lisp('(progn (setq e (ms-insert-at "%s" "%s" %s (list 0 0) 1.0 0 %s)) "ok")'
             % (cat, base, '"%s"' % state if state else "nil", '(list "%s")' % att if att else "nil"))
        (x0, y0), (x1, y1) = c.tool("inspect_drawing")["extents"]
        lisp('(progn (entdel e) "ok")')
        name = base + ("-" + state if state else "")
        out.append('  ("%s" %.3f %.3f %.3f %.3f)' % (name, (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0))
    lisp('(command "-insert" (ms-path "CADCraft/Blocks/T_Signals/TactilePaving.dwg") (list 0 0) 1 1 0)')
    (x0, y0), (x1, y1) = c.tool("inspect_drawing")["extents"]
    out.append('  ("TactilePaving" %.3f %.3f %.3f %.3f)' % ((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0))
    body = A + "\n;; (block centre-x centre-y width height), at scale 1 and rotation 0\n(setq *ms-key-box* '(\n" + \
        "\n".join(out) + "))\n" + B
    s = open(LSP, encoding="utf-8").read()
    i, j = s.index(A), s.index(B) + len(B)
    open(LSP, "w", encoding="utf-8").write(s[:i] + body + s[j:])
    print(len(out), "symbols measured")


if __name__ == "__main__":
    main()
