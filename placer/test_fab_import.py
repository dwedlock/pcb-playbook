"""Fab-file import with no camera and no OpenCV: a made-up board written as the files a fab order holds.

usage: python test_fab_import.py

Checks the two things a JLC-style order got wrong: the BOM (saved with a byte-order mark, as spreadsheets do) is read,
and its package names stand in for a pick-and-place file that has none, so each paste pad goes to its own part and a
header's drilled pins go to the header.
"""
import os
import tempfile

import import_fab
import load_board

BOM = "﻿Designator,Footprint,Quantity,Value,LCSC Part #\nR1,0402,1,5.1k,C25905\nR2,0402,1,5.1k,C25905\n" \
      "J1,USB_C_Receptacle,1,USB-C,C165948\nJ2,PinHeader_1x04_P2.54mm,1,header,C124378\n"
PNP = "﻿Designator,Mid X,Mid Y,Rotation,Layer\nR1,10,-10,0,top\nR2,10,-13,0,top\nJ1,6,-11.5,270,top\nJ2,30,-12,270,top\n"
# top paste: two pads per resistor, six for the connector 2 to 4 mm from them
PADS = [(9.5, -10), (10.5, -10), (9.5, -13), (10.5, -13)] + [(6.0, -9.0 - 1.0 * k) for k in range(6)]
DRILL = "M48\nMETRIC\nT1C1.000\n%\nT1\n" + "".join(f"X30.0Y-{8.19 + 2.54 * k:.2f}\n" for k in range(4)) + "M30\n"


def paste():
    out = ["%FSLAX46Y46*%", "%MOMM*%", "%TF.FileFunction,Paste,Top*%", "%ADD10R,0.500000X0.600000*%", "D10*"]
    out += [f"X{int(round(x * 1e6))}Y{int(round(y * 1e6))}D03*" for x, y in PADS]
    return "\n".join(out + ["M02*"]) + "\n"


def main():
    with tempfile.TemporaryDirectory() as d:
        files = {"bom.csv": BOM, "positions.csv": PNP, "b-F_Paste.gtp": paste(), "b-PTH.drl": DRILL}
        for name, text in files.items():
            open(os.path.join(d, name), "w", encoding="utf-8", newline="\n").write(text)
        kind = load_board.table_kind(os.path.join(d, "bom.csv"), load_board.head(os.path.join(d, "bom.csv")))
        assert kind == "bom", kind
        print("ok   a BOM saved with a byte-order mark is recognised")
        m = import_fab.build_model(os.path.join(d, "positions.csv"), [os.path.join(d, "b-PTH.drl")],
                                   paste=os.path.join(d, "b-F_Paste.gtp"), bom=os.path.join(d, "bom.csv"))
        pads = {p["ref"]: len(p["pads"]) for p in m["parts"]}
        assert {p["ref"]: p["footprint"] for p in m["parts"]}["R1"] == "0402", m["parts"][0]
        print("ok   package names come from the BOM when the pick-and-place file has none")
        assert pads.get("R1") == 2 and pads.get("R2") == 2 and pads.get("J1") == 6, pads
        print("ok   each resistor keeps its two pads; the connector beside them keeps its six")
        assert pads.get("J2") == 4 and "_DRILLS" not in pads, pads
        print("ok   a header's four drilled pins go to the header, none left over")
    print("test_fab_import: all passed")


if __name__ == "__main__":
    main()
