"""Tests for jlc_bom.py (any Python 3; no KiCad needed).

    python test_jlc_bom.py

Covers: lines that share an LCSC part merged into one (designators, summed quantity, distinct values and footprints),
lines with no part number and DNP lines left in place, the file's byte-order mark, line ends and quoting kept, and
`check` failing a BOM that repeats a part number (cs_probe's 11 part numbers on 28 lines, docs/02 section 59).
"""
import csv
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jlc_bom as J  # noqa: E402

HDR = "Designator,Footprint,Quantity,Value,LCSC Part #"
BOM = [HDR,
       '"C1, C43",0603,2,1uF 50V,C15849',
       '"C150, C151",0402,2,DNP,',
       'C132,0603,1,1uF 16V,C15849',
       'D8,D_SOD-323,1,DNP,C3040452',
       'R99,2512,1,DNP,',
       'SW1,SW_TS-1187A,1,RESET,C318884',
       '"C168, C171, C172",0603,3,1uF 10V,C15849',
       'SW2,SW_TS-1187A,1,BOOTSEL,C318884',
       'U1,QFN-56,1,RP2350B,C42411118']


def write(lines, bom=True, eol="\r\n"):
    fd, p = tempfile.mkstemp(suffix=".csv")
    os.close(fd)
    open(p, "wb").write((b"\xef\xbb\xbf" if bom else b"") + eol.join(lines + [""]).encode("utf-8"))
    return p


def rows_of(p):
    return list(csv.reader(io.StringIO(open(p, encoding="utf-8-sig", newline="").read(), newline="")))


def test_merge():
    p = write(BOM)
    assert J.main(["check", p]) == 1
    assert J.main(["merge", p]) == 0
    raw = open(p, "rb").read()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    rows = rows_of(p)
    assert rows[0] == HDR.split(",")
    assert rows[1] == ["C1, C43, C132, C168, C171, C172", "0603", "6", "1uF 50V / 1uF 16V / 1uF 10V", "C15849"]
    assert rows[2] == ["C150, C151", "0402", "2", "DNP", ""]                    # no part number: in place
    assert rows[3] == ["D8", "D_SOD-323", "1", "DNP", "C3040452"]              # DNP with a code: in place, unmerged
    assert rows[4] == ["R99", "2512", "1", "DNP", ""]
    assert rows[5] == ["SW1, SW2", "SW_TS-1187A", "2", "RESET / BOOTSEL", "C318884"]
    assert rows[6] == ["U1", "QFN-56", "1", "RP2350B", "C42411118"]
    assert len(rows) == 7
    assert J.main(["check", p]) == 0
    os.remove(p)


def test_dnp_never_merges_with_fitted():
    p = write([HDR, "D8,D_SOD-323,1,DNP,C3040452", "D9,D_SOD-323,1,BAT54,C3040452"], bom=False, eol="\n")
    assert J.main(["check", p]) == 0                                            # one fitted line: nothing to merge
    J.main(["merge", p])
    raw = open(p, "rb").read()
    assert not raw.startswith(b"\xef\xbb\xbf") and b"\r\n" not in raw
    assert rows_of(p)[1:] == [["D8", "D_SOD-323", "1", "DNP", "C3040452"],
                              ["D9", "D_SOD-323", "1", "BAT54", "C3040452"]]
    os.remove(p)


def test_quantity_must_match():
    p = write([HDR, '"C1, C2",0603,3,1uF,C15849', "C3,0603,1,1uF,C15849"])
    try:
        J.main(["merge", p])
    except SystemExit as e:
        assert "quantity" in str(e)
    else:
        raise AssertionError("a quantity that does not match the designators must stop the merge")
    os.remove(p)


def test_out_leaves_source():
    p = write(BOM)
    before = open(p, "rb").read()
    out = p + ".merged.csv"
    J.main(["merge", p, "--out", out])
    assert open(p, "rb").read() == before and len(rows_of(out)) == 7
    os.remove(p)
    os.remove(out)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("test_jlc_bom: all passed")
