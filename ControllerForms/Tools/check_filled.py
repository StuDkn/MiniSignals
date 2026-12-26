"""Checks a filled-in workbook against the blank one: python3 check_filled.py blank.xlsx filled.xlsx
Only unlocked cells may differ, choices must be ones the form offers, and nothing else may be lost."""
import os
import posixpath
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book


def cells(ref):
    for r in ref.split():
        a, _, b = r.partition(":")
        (c0, r0), (c1, r1) = book.split(a), book.split(b or a)
        for c in range(c0, c1 + 1):
            for q in range(r0, r1 + 1):
                yield book.col(c) + str(q)


def check(blank, filled):
    A, B, bad, n = book.Book(blank), book.Book(filled), [], 0
    def same(name): return A.files[name] == B.files.get(name)
    for name in A.files:
        if name not in B.files:
            bad.append("lost: " + name)
        elif not same(name) and not re.match(r"xl/(worksheets/|drawings/(_rels/)?drawing|workbook\.xml$|_rels/workbook\.xml\.rels$)|\[Content", name):
            bad.append("changed: " + name)
    for name, data in B.files.items():
        if name.endswith((".xml", ".rels", ".vml")):
            try:
                ET.fromstring(data)
            except ET.ParseError as e:
                if name not in A.files or not same(name):
                    bad.append("broken: %s %s" % (name, e))
        if name.endswith(".rels"):
            base = posixpath.dirname(posixpath.dirname(name))
            ids = re.findall(rb'\bId="([^"]+)"', data)
            if len(ids) != len(set(ids)):
                bad.append("two parts with one id: " + name)
            for m in re.findall(r"<Relationship [^>]*>", data.decode()):
                t = re.search(r'Target="([^"]+)"', m)[1]
                if "External" not in m and not t.startswith("#") and (t.lstrip("/") if t.startswith("/") else posixpath.normpath(posixpath.join(base, t))) not in B.files:
                    bad.append("%s: nothing at %s" % (name, t))
        if re.match(r"xl/drawings/drawing\d+\.xml", name):
            ids = re.findall(rb'cNvPr id="(\d+)"', data)
            if len(ids) != len(set(ids)) and not (name in A.files and same(name)):
                bad.append("two shapes with one id: " + name)
    for s, a in A.sheets.items():
        b = B.sheets[s]
        a.xml, b.xml
        for part in (r"<sheetProtection[^>]*>", r"<mergeCells.*?</mergeCells>", r"<dataValidations.*?</dataValidations>", r"<cols>.*?</cols>", r"<pageSetup[^>]*>", r"<conditionalFormatting.*</conditionalFormatting>"):
            if re.findall(part, a.xml, re.S) != re.findall(part, b.xml, re.S):
                bad.append("%s: %s changed" % (s, part[:14]))
        offers = {}
        for m in re.findall(r"<dataValidation (.*?)</dataValidation>", a.xml, re.S):
            f = re.search(r"<formula1>(.*?)</formula1>", m, re.S)
            if 'type="list"' in m and f:
                f = f[1].replace("&quot;", '"')
                if f.startswith('"'):
                    ok = [x.strip() for x in f.strip('"').split(",")]
                else:
                    ok = [b.text(c) for c in cells(f.replace("$", ""))]
                for c in cells(re.search(r'sqref="([^"]+)"', m)[1]):
                    offers[c] = ok
        if list(a.cells) != list(b.cells):
            bad.append(s + ": cells lost")
        for r in a.cells:
            fa, fb = (re.findall(r"<f.*?</f>|<f[^>]*/>", x.cells[r][1]) for x in (a, b))
            if fa != fb:
                bad.append("%s %s: formula changed" % (s, r))
            sa, sb = (re.search(r'\bs="\d+"', x.cells[r][0]) for x in (a, b))
            if (sa and sa[0]) != (sb and sb[0]):
                bad.append("%s %s: style changed" % (s, r))
            if not fa and a.text(r) != b.text(r):
                n += 1
                if not a.free(r):
                    bad.append("%s %s: a locked cell was changed" % (s, r))
                if r in offers and b.text(r) and b.text(r) not in offers[r] and offers[r] != [""]:
                    bad.append("%s %s: %r is not one of %s" % (s, r, b.text(r), offers[r][:6]))
    return n, bad


if __name__ == "__main__":
    wrong = 0
    for f in sys.argv[2:]:
        n, bad = check(sys.argv[1], f)
        wrong += len(bad)
        print("%s: %d cells filled in, %d problems" % (os.path.basename(f), n, len(bad)))
        for b in bad[:20]:
            print("   " + b)
    sys.exit(1 if wrong else 0)
