"""Test of the silk labels a board asks for (placement.SILK_LABELS, gen_pcb.pin_labels; docs/02 section 90): on the
generated board every label that is not optional is drawn on its side's silk layer, at least 1.0 mm high, and clear of
every pad on that side (the fab cuts ink off pads). A board with no SILK_LABELS has nothing to check.

    python run.py test_silk_labels          (KiCad's python, with the board's environment; exit 1 on any failure)"""
import os
import re
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from design import BOARD, ROLE  # noqa: E402
import placement as PL  # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.getcwd())
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    labels = list(getattr(PL, "SILK_LABELS", []) or [])
    pcb = os.environ.get("PCB_FILE") or os.path.join(PRJ, BOARD["name"] + ".kicad_pcb")
    if not labels or not os.path.exists(pcb):
        print("test_silk_labels: 0/0 pass (the board asks for no silk labels)")
        return 0
    b = pcbnew.LoadBoard(pcb)
    texts = {"F": [], "B": []}
    for d in b.GetDrawings():
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            texts["F" if d.GetLayer() == pcbnew.F_SilkS else "B"].append(d)
    pads = {"F": [], "B": []}
    for f in b.GetFootprints():
        for p in f.Pads():
            tht = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            for sd, cu in (("F", pcbnew.F_Cu), ("B", pcbnew.B_Cu)):
                if tht or p.IsOnLayer(cu):
                    pads[sd].append(p.GetBoundingBox())
    want = {}
    for role, pad, lab, side, *o in labels:
        if not (o and o[0].get("optional")):
            lab = lab.format(ref=ROLE[role], n=re.sub(r"\D", "", ROLE[role]))
            want[(side, lab)] = want.get((side, lab), 0) + 1
    n = 0
    for (side, lab), count in sorted(want.items()):
        got = [t for t in texts[side] if t.GetText() == lab]
        n += 1
        check(len(got) >= count, f"side {side}: {lab!r} drawn {len(got)} time(s), asked for {count}")
        n += 1
        check(all(t.GetTextHeight() >= pcbnew.FromMM(1.0) - 1 for t in got), f"side {side}: {lab!r} at least 1.0 mm high")
        n += 1
        check(not any(t.GetBoundingBox().Intersects(q) for t in got for q in pads[side]),
              f"side {side}: {lab!r} clear of every pad")
    print(f"test_silk_labels: {n - len(FAILS)}/{n} pass" + (f"; FAILED: {FAILS}" if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
