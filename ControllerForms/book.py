"""Fills in an Excel workbook without disturbing the rest of it.

The specification forms are locked, with pop-up notes, logos and drop-down lists that the usual
spreadsheet packages lose when they save. So the file is opened as what it is, a zip of XML, and only
the cells, pictures and drawings that are wanted are changed. Needs nothing but Python itself.
"""
import hashlib
import html
import json
import os
import posixpath
import re
import struct
import zipfile

EMU = 9525                                             # in a pixel
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WSDR = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/'
        'spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="%s">%s</xdr:wsDr>')
RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        'relationships">%s</Relationships>')
CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/customXml"
OURS = "urn:minisignals:controller-forms"              # the record of what was filled in, kept in the workbook where Excel keeps it too
ANCHOR = re.compile(r"<xdr:(oneCellAnchor|twoCellAnchor|absoluteAnchor)\b.*?</xdr:\1>", re.S)
CELL = re.compile(r'<c r="([A-Z]+\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)


def esc(s): return html.escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s)), quote=True)


def col(n):
    """1 -> A, 27 -> AA."""
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def split(ref):
    """'AB12' -> (28, 12)."""
    m = re.match(r"([A-Z]+)(\d+)$", ref)
    n = 0
    for c in m[1]:
        n = n * 26 + ord(c) - 64
    return n, int(m[2])


class Sheet:
    def __init__(self, book, name, part, index):
        self.book, self.name, self.part, self.index = book, name, part, index
        self._xml = None
        self.put, self.shapes, self.clear = {}, [], False
        self.foot, self.date, self.drawn, self.lose = set(), None, {}, None   # cells at the foot, and the date in them; {cell: what is drawn there}; the shapes to take off, if any may be
        self.off, self.hide = False, False              # off: left as it came; hide: hidden in the saved workbook

    @property
    def xml(self):
        if self._xml is None:
            self._xml = self.book.read(self.part)
            self.cells = {}
            for m in CELL.finditer(self._xml):
                self.cells[m[1]] = (m[2], m[3] or "")
            self.merged = {}
            for r in re.findall(r'<mergeCell ref="([^"]+)"', self._xml):
                self.merged[r.split(":")[0]] = r
        return self._xml

    def __getattr__(self, name):
        """The cells are read from the file when they are first asked for."""
        if name in ("cells", "merged") and self._xml is None:
            self.xml
            return self.__dict__[name]
        raise AttributeError(name)

    def text(self, ref):
        """What a cell says in the file as it was opened."""
        self.xml
        a, body = self.cells.get(ref, ("", ""))
        v = re.search(r"<v>([^<]*)</v>", body)
        if 't="inlineStr"' in a:
            return html.unescape("".join(re.findall(r"<t[^>]*>([^<]*)</t>", body)))
        if not v:
            return ""
        return self.book.strings[int(v[1])] if 't="s"' in a else html.unescape(v[1])

    def free(self, ref):
        """Whether a cell is there to be filled in: not locked, and not worked out by the form."""
        self.xml
        if ref not in self.cells:
            return False
        a, body = self.cells[ref]
        s = re.search(r'\bs="(\d+)"', a)
        return self.book.unlocked[int(s[1]) if s else 0] and "<f" not in body

    def set(self, ref, value):
        """Fill a cell in; returns whether it could be. Numbers go in as numbers."""
        if self.off or value is None or value == "":
            return False
        if not self.free(ref):
            raise KeyError("%s %s is not a cell to be filled in" % (self.name, ref))
        self.put[ref] = value
        return True

    def wipe(self, ref):
        """Empty a cell that the form comes with filled in."""
        if self.free(ref) and not self.off:
            self.put[ref] = None

    def find(self, label):
        """The cell with this label."""
        self.xml
        def plain(s): return re.sub(r"[^a-z0-9]", "", s.lower())
        for r in self.cells:
            if plain(self.text(r)) == plain(label):
                return r

    def after(self, ref):
        """The next cell to fill in to the right of one."""
        c, r = split(ref)
        for k in range(c + 1, c + 30):
            if self.free(col(k) + str(r)):
                return col(k) + str(r)

    # -- places on the sheet, in EMU
    def width(self, c):
        self.xml
        if not hasattr(self, "widths"):
            self.widths = [(int(a), int(b), float(w)) for a, b, w in
                           re.findall(r'<col min="(\d+)" max="(\d+)" width="([\d.]+)"', self._xml)]
        w = next((w for a, b, w in self.widths if a <= c <= b), 9.140625)
        return int(w * 7 + 0.5) * EMU

    def height(self, r):
        self.xml
        if not hasattr(self, "heights"):
            self.heights = {int(re.search(r'\br="(\d+)"', m)[1]): float(h[1]) for m in re.findall(r"<row [^>]*>", self._xml)
                            for h in [re.search(r'\bht="([\d.]+)"', m)] if h}
            d = re.search(r'defaultRowHeight="([\d.]+)"', self._xml)
            self.usual = float(d[1]) if d else 12.75
        return int(self.heights.get(r, self.usual) * 96 / 72 + 0.5) * EMU

    def box(self, ref):
        """(first column, first row, width, height) of a cell, with those it is merged with."""
        self.xml
        a, _, b = self.merged.get(ref, ref).partition(":")
        (c0, r0), (c1, r1) = split(a), split(b or a)
        return c0, r0, sum(self.width(c) for c in range(c0, c1 + 1)), sum(self.height(r) for r in range(r0, r1 + 1))

    def _anchor(self, ref, x, y, w, h, body):
        c0, r0, _, _ = self.box(ref)
        self.shapes.append('<xdr:oneCellAnchor><xdr:from><xdr:col>%d</xdr:col><xdr:colOff>%d</xdr:colOff><xdr:row>%d</xdr:row>'
                           '<xdr:rowOff>%d</xdr:rowOff></xdr:from><xdr:ext cx="%d" cy="%d"/>%s<xdr:clientData/></xdr:oneCellAnchor>'
                           % (c0 - 1, x, r0 - 1, y, w, h, body))

    def picture(self, ref, png, alt="", pad=3 * EMU):
        """A PNG as large as fits in a cell, in the middle of it."""
        if self.off:
            return
        with open(png, "rb") as f:
            data = f.read()
        self.drawn[ref] = hashlib.sha1(data).hexdigest()
        pw, ph = struct.unpack(">II", data[16:24])
        _, _, W, H = self.box(ref)
        k = min((W - 2 * pad) / pw, (H - 2 * pad) / ph)
        w, h = int(pw * k), int(ph * k)
        rid = self.book.media(self, data)
        n = self.book.next()
        self._anchor(ref, (W - w) // 2, (H - h) // 2, w, h,
                     '<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="%d" name="Mini Signals picture %d" descr="%s"/><xdr:cNvPicPr><a:picLocks noChangeAspect="1"/>'
                     '</xdr:cNvPicPr></xdr:nvPicPr><xdr:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
                     '<xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                     '</xdr:spPr></xdr:pic>' % (n, n, esc(alt), rid, w, h))

    def diagram(self, ref, prims, alt=""):
        """Lines, areas and letters as shapes that can be edited in Excel, as one group. Each prim's points
        run from 0 to 1 across and down the cell."""
        if self.off:
            return
        self.drawn[ref] = hashlib.sha1((alt + repr(prims)).encode()).hexdigest()
        _, _, W, H = self.box(ref)
        out = []
        for p in prims:
            n = self.book.next()
            if p["t"] == "text":
                w, h = p["w"] * EMU, 17 * EMU
                x, y = (min(max(int(q * L) - s // 2, 0), L - s) for q, L, s in zip(p["at"], (W, H), (w, h)))
                out.append('<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="%d" name="Letter %d"/><xdr:cNvSpPr txBox="1"/></xdr:nvSpPr>'
                           '<xdr:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                           '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln w="6350"><a:solidFill><a:srgbClr val="%s"/></a:solidFill></a:ln></xdr:spPr>'
                           '<xdr:txBody><a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"/><a:p><a:pPr algn="ctr"/>'
                           '<a:r><a:rPr lang="en-GB" sz="900" b="1"><a:solidFill><a:srgbClr val="000000"/></a:solidFill><a:latin typeface="Arial"/></a:rPr>'
                           '<a:t>%s</a:t></a:r></a:p></xdr:txBody></xdr:sp>' % (n, n, x, y, w, h, p.get("rgb", "7F7F7F"), esc(p["s"])))
                continue
            pts = [(int(x * W), int(y * H)) for x, y in p["pts"]]
            x0, y0 = min(x for x, _ in pts), min(y for _, y in pts)
            w, h = max(x for x, _ in pts) - x0, max(y for _, y in pts) - y0
            path = "".join("<a:%s><a:pt x=\"%d\" y=\"%d\"/></a:%s>" % (k, x - x0, y - y0, k)
                           for i, (x, y) in enumerate(pts) for k in ["lnTo" if i else "moveTo"])
            if p["t"] == "fill":
                look = '<a:solidFill><a:srgbClr val="%s"/></a:solidFill><a:ln><a:noFill/></a:ln>' % p["rgb"]
                path += "<a:close/>"
            else:
                look = '<a:noFill/><a:ln w="%d"><a:solidFill><a:srgbClr val="%s"/></a:solidFill>%s<a:round/>%s%s</a:ln>' % (
                    p["w"] * EMU, p["rgb"], '<a:prstDash val="dash"/>' if p.get("dash") else "",
                    '<a:headEnd type="%s"/>' % p["head"] if p.get("head") else "", '<a:tailEnd type="%s"/>' % p["tail"] if p.get("tail") else "")
            out.append('<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="%d" name="Shape %d"/><xdr:cNvSpPr/></xdr:nvSpPr><xdr:spPr>'
                       '<a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
                       '<a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="%d" h="%d"%s>%s</a:path></a:pathLst></a:custGeom>%s</xdr:spPr></xdr:sp>'
                       % (n, n, x0, y0, w, h, w, h, "" if p["t"] == "fill" else ' fill="none"', path, look))
        n = self.book.next()
        self._anchor(ref, 0, 0, W, H, '<xdr:grpSp><xdr:nvGrpSpPr><xdr:cNvPr id="%d" name="Mini Signals diagram %d" descr="%s"/><xdr:cNvGrpSpPr/></xdr:nvGrpSpPr>'
                     '<xdr:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/><a:chOff x="0" y="0"/><a:chExt cx="%d" cy="%d"/></a:xfrm>'
                     '</xdr:grpSpPr>%s</xdr:grpSp>' % (n, n, esc(alt), W, H, W, H, "".join(out)))


class Book:
    def __init__(self, path):
        with zipfile.ZipFile(path) as z:
            self.files = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
        self.count, self.changed = 2000, set()
        if "xl/workbook.xml" not in self.files:
            raise ValueError("That is not an Excel workbook (.xlsx).")
        self.strings = [html.unescape("".join(re.findall(r"<t(?: [^>]*)?>([^<]*)</t>", re.sub(r"<rPh.*?</rPh>", "", s, flags=re.S))))
                        for s in re.findall(r"<si>(.*?)</si>", self.read("xl/sharedStrings.xml"), re.S)]
        xfs = re.search(r"<cellXfs.*?</cellXfs>", self.read("xl/styles.xml"), re.S)[0]
        self.unlocked = [bool(re.search(r'\blocked="(0|false)"', x)) for x in re.findall(r"<xf [^>]*?/>|<xf .*?</xf>", xfs, re.S)]
        self.sheets = {}
        rel = self.rels("xl/workbook.xml")
        for i, m in enumerate(re.findall(r"<sheet [^>]*>", self.read("xl/workbook.xml"))):
            name = html.unescape(re.search(r'name="([^"]+)"', m)[1])
            self.sheets[name] = Sheet(self, name, rel[re.search(r'r:id="([^"]+)"', m)[1]][1], i)

    def read(self, part): return self.files[part].decode("utf-8")
    def write(self, part, text): self.files[part] = text.encode("utf-8")

    def next(self):
        self.count += 1
        return self.count

    @staticmethod
    def _rels(part): return posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")

    def rels(self, part):
        """{id: (type, part)} of what a part uses."""
        out, name = {}, self._rels(part)
        for m in re.findall(r"<Relationship [^>]*>", self.read(name) if name in self.files else ""):
            a = dict(re.findall(r'(\w+)="([^"]*)"', m))
            t = a["Target"]
            out[a["Id"]] = (a["Type"].rsplit("/", 1)[1], t.lstrip("/") if t.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(part), t)))
        return out

    def relate(self, part, kind, target):
        """Say that one part uses another; returns the id for it."""
        name, have = self._rels(part), self.rels(part)
        rid = next("rId%d" % i for i in range(1, 9999) if "rId%d" % i not in have)
        ln = '<Relationship Id="%s" Type="%s/%s" Target="%s"/>' % (rid, REL, kind, posixpath.relpath(target, posixpath.dirname(part)))
        old = self.read(name) if name in self.files else RELS % ""
        self.write(name, old.replace("</Relationships>", ln + "</Relationships>") if "</Relationships>" in old else RELS % ln)
        return rid

    def drawing(self, sheet):
        """The part that holds a sheet's shapes, made if it has none."""
        d = next((t for k, t in self.rels(sheet.part).values() if k == "drawing"), None)
        if not d:
            d = next("xl/drawings/drawing%d.xml" % i for i in range(1, 9999) if "xl/drawings/drawing%d.xml" % i not in self.files)
            self.write(d, WSDR % (REL, ""))
            rid = self.relate(sheet.part, "drawing", d)
            t = self.read("[Content_Types].xml")
            self.write("[Content_Types].xml", t.replace("</Types>", '<Override PartName="/%s" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/></Types>' % d))
            x, tag = sheet.xml, '<drawing r:id="%s"/>' % rid
            at = min([i for i in (x.find(k) for k in ("<legacyDrawing", "<picture", "<oleObjects", "<controls", "<tableParts", "<extLst", "</worksheet>")) if i >= 0])
            sheet._xml = x[:at] + tag + x[at:]
        return d

    def media(self, sheet, data):
        name = next((n for n, d in self.files.items() if n.startswith("xl/media/forms") and d == data), None)
        if not name:
            name = next(n for n in iter(lambda: "xl/media/forms%d.png" % self.next(), None) if n not in self.files)
            self.files[name] = data
            t = self.read("[Content_Types].xml")
            if 'Extension="png"' not in t:
                self.write("[Content_Types].xml", re.sub(r"(<Types[^>]*>)", r'\1<Default Extension="png" ContentType="image/png"/>', t, count=1))
        return self.relate(self.drawing(sheet), "image", name)

    def anchors(self, sheet):
        """What is on a sheet: [(its XML, id and name, what it is described as)]."""
        d = next((t for k, t in self.rels(sheet.part).values() if k == "drawing"), None)
        out = []
        for m in ANCHOR.finditer(self.read(d) if d else ""):
            p = re.search(r"<xdr:cNvPr [^>]*>", m[0])
            a = dict(re.findall(r'(\w+)="([^"]*)"', p[0])) if p else {}
            out.append((m[0], (a.get("id"), a.get("name")), html.unescape(a.get("descr", ""))))
        return out

    def tidy(self, sheet):
        """Lose the pictures that nothing on a sheet shows any more."""
        d = next((t for k, t in self.rels(sheet.part).values() if k == "drawing"), None)
        if not d:
            return
        x, name = self.read(d), self._rels(d)
        for rid, (kind, part) in self.rels(d).items():
            if kind == "image" and '"%s"' % rid not in x:
                self.write(name, re.sub(r'<Relationship [^>]*\bId="%s"[^>]*?/>' % rid, "", self.read(name)))
                if not any(self.files[n].find(posixpath.basename(part).encode() + b'"') >= 0 for n in self.files if n.endswith(".rels")):
                    self.files.pop(part, None)

    def spare_ids(self):
        """Start numbering after the shapes that are there already."""
        ids = [int(i) for n in self.files if n.startswith("xl/drawings/drawing") for i in re.findall(r'cNvPr id="(\d+)"', self.read(n))]
        self.count = max([self.count] + [i for i in ids if i < 10 ** 9])

    def _record(self):
        return next((n for n, x in self.files.items() if re.match(r"customXml/item\d+\.xml$", n) and OURS.encode() in x), None)

    def record(self):
        """What Mini Signals put in this workbook before, or None."""
        n = self._record()
        try:
            return json.loads(html.unescape(re.search(r"<[^>]*%s[^>]*>(.*)</" % OURS, self.read(n), re.S)[1])) if n else None
        except (TypeError, ValueError):
            return None

    def keep(self, what):
        n = self._record()
        if not n:
            i = next(i for i in range(1, 999) if "customXml/item%d.xml" % i not in self.files)
            n, props = "customXml/item%d.xml" % i, "customXml/itemProps%d.xml" % i
            self.write(props, '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n<ds:datastoreItem ds:itemID="{5D0B7C52-6E0B-4C0B-9F55-2C1B7A4E9D31}" '
                       'xmlns:ds="%s"><ds:schemaRefs><ds:schemaRef ds:uri="%s"/></ds:schemaRefs></ds:datastoreItem>' % (CUSTOM, OURS))
            self.files[n] = b""
            self.relate(n, "customXmlProps", props)
            self.relate("xl/workbook.xml", "customXml", n)
            t = self.read("[Content_Types].xml")
            if 'Extension="xml"' not in t:
                t = re.sub(r"(<Types[^>]*>)", r'\1<Default Extension="xml" ContentType="application/xml"/>', t, count=1)
            self.write("[Content_Types].xml", t.replace("</Types>", '<Override PartName="/%s" ContentType="application/vnd.openxmlformats-officedocument.customXmlProperties+xml"/></Types>' % props))
        self.write(n, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<forms xmlns="%s">%s</forms>' % (OURS, esc(json.dumps(what, sort_keys=True))))

    def unhide(self, names):
        """Show these sheets if they are hidden; returns those that were."""
        out, x = [], self.read("xl/workbook.xml")
        def mark(m):
            n = html.unescape(re.search(r'name="([^"]+)"', m[0])[1])
            if n not in names or not re.search(r'\bstate="\w*[hH]idden"', m[0]):
                return m[0]
            out.append(n)
            return re.sub(r'\s*\bstate="\w*"', "", m[0])
        self.write("xl/workbook.xml", re.sub(r"<sheet [^>]*>", mark, x))
        return out

    def hide(self):
        """Hide the sheets marked so. They keep what is in them, and Excel's Unhide brings them back."""
        shown = [s for s in self.sheets.values() if not s.hide]
        if not shown:
            raise RuntimeError("Every section is ticked to be hidden. A workbook needs at least one that shows.")
        x, n = self.read("xl/workbook.xml"), iter(self.sheets.values())
        def mark(m): return re.sub(r'\s*\bstate="\w*"', "", m[0]).replace("<sheet ", '<sheet state="hidden" ', 1) if next(n).hide else m[0]
        x = re.sub(r"<sheet [^>]*>", mark, x)
        x = re.sub(r'(<workbookView\b[^>]*?)\s+(?:activeTab|firstSheet)="\d+"', r"\1", re.sub(r'(<workbookView\b[^>]*?)\s+(?:activeTab|firstSheet)="\d+"', r"\1", x))
        first = shown[0].index                                   # it opens on the first that shows, and only that one is selected
        self.write("xl/workbook.xml", x.replace("<workbookView ", '<workbookView firstSheet="%d" activeTab="%d" ' % (first, first), 1))
        for s in self.sheets.values():
            v = re.sub(r'(<sheetView\b[^>]*?)\s+tabSelected="[^"]*"', r"\1", s.xml)
            s._xml = v.replace("<sheetView ", '<sheetView tabSelected="1" ', 1) if s is shown[0] else v

    def save(self, path):
        for s in self.sheets.values():
            if s.put:
                def cell(m):
                    if m[1] not in s.put:
                        return m[0]
                    v = s.put[m[1]]
                    a = re.sub(r'\s*\bt="[^"]*"', "", m[2]).rstrip()
                    if v is None:
                        return '<c r="%s"%s/>' % (m[1], a)
                    if isinstance(v, (int, float)):
                        return '<c r="%s"%s><v>%s</v></c>' % (m[1], a, v)
                    return '<c r="%s"%s t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (m[1], a, esc(v))
                s._xml = CELL.sub(cell, s.xml)
            if s.shapes or s.lose or s.clear and not s.off:
                d = self.drawing(s)
                x = self.read(d)
                for w in s.lose or ():
                    x = x.replace(w, "", 1)
                if s.clear:                                   # the form's own example shapes
                    x = re.sub(r"(<xdr:wsDr[^>]*>).*(</xdr:wsDr>)", r"\1\2", x, flags=re.S)
                x = re.sub(r"(<xdr:wsDr[^>]*)/>", r"\1></xdr:wsDr>", x)
                if "xmlns:r=" not in x.split("<xdr:wsDr", 1)[1].split(">", 1)[0]:
                    x = x.replace("<xdr:wsDr", '<xdr:wsDr xmlns:r="%s"' % REL, 1)
                self.write(d, x.replace("</xdr:wsDr>", "".join(s.shapes) + "</xdr:wsDr>"))
            if s.lose is not None:
                self.tidy(s)
        if any(s.hide for s in self.sheets.values()):
            self.hide()
        # every worked-out cell is worked out again when the file is opened, so its old answer goes
        def again(m):
            if not m[3] or "<f" not in m[3]:
                return m[0]
            return '<c r="%s"%s>%s</c>' % (m[1], re.sub(r'\s*\bt="[^"]*"', "", m[2]), re.sub(r"<v>.*?</v>|<v/>", "", m[3], flags=re.S))
        for s in self.sheets.values():
            self.write(s.part, CELL.sub(again, s.xml))
        x = self.read("xl/workbook.xml")
        x = re.sub(r"<calcPr[^>]*/>", '<calcPr calcId="191029" fullCalcOnLoad="1"/>', x)
        self.write("xl/workbook.xml", x)
        tmp = path + ".part"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for n in sorted(self.files, key=lambda n: (n != "[Content_Types].xml", not n.startswith("_rels"))):
                z.writestr(n, self.files[n])
        os.replace(tmp, path)
