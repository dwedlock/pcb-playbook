"""Tests for fab_shopping.py on a made-up board folder (no KiCad needed): consigned, hand-fit and unsourced lines are
listed, fab-loaded lines are not, and the quantities carry spares.
    python test_fab_shopping.py"""
import csv
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fab_shopping as FS                       # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


BOM = [["Qty", "References", "Value", "Footprint", "LCSC", "MPN", "JLC class", "Stock 2026-10-19 (JLC live)",
        "USD each @10 (JLC 2026-10-19)", "Side", "DNP", "Description"],
       ["1", "U5", "BQ25628E", "QFN", "C18221178", "BQ25628ERYKR", "Extended", "188", "3.077", "top", "", "charger"],
       ["3", "R1 R2 R3", "10k", "0402", "C25744", "0402WGF1002TCE", "Basic", "100000", "0.001", "top", "", "pull-up"],
       ["1", "J1", "Header", "THT", "", "", "", "", "", "top", "", "header, no LCSC"],
       ["1", "J2", "Plug", "THT", "C1234", "PLUG-1", "Extended", "50", "0.50", "top", "", "hand-fit plug"],
       ["1", "R9", "0R", "0402", "C17168", "0402WGF0000TCE", "Basic", "1", "0.001", "top", "DNP", "not fitted"]]


def make(board_py):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "gateA"))
    with open(os.path.join(d, "gateA", "BOM_t.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(BOM)
    open(os.path.join(d, "board.py"), "w").write('NAME = "t"\n' + board_py)
    return d


def run(board_py):
    d = make(board_py)
    sys.argv = ["fab_shopping.py", d]
    try:
        rc = FS.main()
        md = open(os.path.join(d, "fab", "SHOPPING_LIST.md"), encoding="utf-8").read()
        dk = list(csv.reader(open(os.path.join(d, "fab", "shopping_digikey.csv"), encoding="utf-8")))
        lc = list(csv.reader(open(os.path.join(d, "fab", "shopping_lcsc.csv"), encoding="utf-8")))
        return rc, md, dk, lc
    finally:
        shutil.rmtree(d)


def main():
    rc, md, dk, lc = run('FAB_CONSIGNED = ["U5"]\nFAB_HAND_FIT = {"J2": "right-angle plug"}\n')
    refs = [r[3] for r in dk[1:]]
    check(sorted(refs) == ["J1", "J2", "U5"], f"consigned, hand-fit and unsourced lines listed, fab-loaded not ({refs})")
    check(next(r for r in dk[1:] if r[3] == "U5")[2] == "6", "5 boards plus 10 % rounds up to 6")
    check("no MPN" in md and rc == 1, "a line with no MPN is flagged and the script exits 1")
    check([r[4] for r in lc[1:]] == ["U5", "J2"], "the LCSC list carries only lines with an LCSC number")
    check("DigiKey first" in md and "Nothing has been looked up online" in md, "the list says where to upload it")
    rc, md, dk, lc = run('FAB_CONSIGNED = ["R1 pull-up: owner stock"]\nFAB_QTY = 10\n')
    r1 = [r for r in dk[1:] if r[3] == "R1"]
    check(r1 and r1[0][2] == "12", "a small part gets at least 2 spares (10 boards: 10 + 2)")
    check("owner stock" in md, "a sentence entry keeps its note")
    rc, md, dk, lc = run('FAB_CONSIGNED = ["U99"]\n')
    check("Not in the BOM" in md and "U99" in md and rc == 1, "a board.py ref missing from the BOM is reported")
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
