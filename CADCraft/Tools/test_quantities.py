"""Tests of the sums and ticks of Quantities and Cost: python3 Tools/test_quantities.py"""
import os
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Quantities as QT

a, b = QT.Row("Ducting", 1, "Duct", "100 mm", 10, "m"), QT.Row("Ducting", 2, "Cable", "", 5, "m")
c = QT.Row("Road markings", 1, "Stop line", "", 3, "m")
d, e = (QT.Row(QT.EXTRA, i, "Day", "", 1, "No.", extra={"item": "Day", "rate": v}) for i, v in enumerate((100.0, None)))
rows, rates, off = [a, b, c, d, e], {a.key: 2.0}, set()
names = lambda priced=False: "".join(n for n, r in zip("abcde", rows) if r in QT.reported(rows, rates, off, priced))

assert names() == "abcde" and names(True) == "ad"
QT.flip(rows, off, a)
assert names() == "bcde" and names(True) == "d"
QT.flip_all(rows, off, {"Ducting"})                        # some ticked: all of them
assert names() == "abcde" and not off
QT.flip_all(rows, off, {"Ducting"})                        # all ticked: none
assert names() == "cde" and off == {"Ducting"}
late = QT.Row("Ducting", 3, "Duct", "50 mm", 1, "m")       # drawn afterwards, under an unticked heading
assert not QT.ticked(late, off)
QT.flip(rows, off, b)                                      # one line under an unticked heading
assert names() == "bcde" and "Ducting" not in off
QT.flip(rows, off, d)                                      # two added items of the same name are apart
assert names() == "bce"
QT.flip_all(rows, off, {r.section for r in rows})
assert names() == "abcde"
QT.flip_all(rows, off, {r.section for r in rows})
assert names() == ""
QT.flip_all(rows, off, {r.section for r in rows})
got = QT.reported(rows, rates, off, True)
t = QT.table(got, rates, 10, 0)
assert [r[1] for r in t[1:3]] == ["Duct", "Day"] and not any("no rate" in str(x) for r in t for x in r)
assert QT.totals(got, rates, 10, 0)["total"] == 132.0 == QT.totals(rows, rates, 10, 0)["total"]
QT.flip(rows, off, d)
assert QT.totals(QT.reported(rows, rates, off), rates, 10, 0)["total"] == 22.0
assert len(QT.rate_rows(rows, rates)) == 4                 # the rates file still has every measured line
print("quantities: right")
