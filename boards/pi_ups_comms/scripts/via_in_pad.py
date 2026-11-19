"""Via-in-pad gate: kicad-python via_in_pad.py [board.kicad_pcb]. Exit 1 if any via's drill or ring overlaps an SMD pad.

The board is ordered with plain tented vias (no filling or capping), so a via whose barrel opens inside a pad's mask/paste
opening drains solder from the joint (starved joints, tombstoning on small parts). Fan-out and the repair router avoid pads;
this check catches whatever else puts one there (Freerouting, hand pre-routes, the GND-island stitcher). Round-3 review PC-4..6.

THERMAL lists the exposed pads that take GND thermal vias on purpose (rev B gate B): the BQ24133's and the LM73606's centre
pads, which TI wants stitched to the inner GND planes. They sit on the gaps between the stencil's paste windows, so the solder
under the part is not over a hole; the eFuse U2 has the same vias as footprint pads (not counted here either).
"""
import sys

import pcbnew

TO = pcbnew.ToMM
THERMAL = {("U3", "25"), ("U5", "31")}      # (reference, pad): GND thermal vias allowed in these exposed pads
path = sys.argv[1] if len(sys.argv) > 1 else __import__("route").PCB
b = pcbnew.LoadBoard(path)
pads = [(fp.GetReference(), p) for fp in b.GetFootprints() for p in fp.Pads()
        if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)]
bad = []
for v in b.GetTracks():
    if v.GetClass() != "PCB_VIA":
        continue
    c = v.GetPosition()
    r = v.GetWidth(pcbnew.F_Cu) // 2
    for ref, p in pads:
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not p.IsOnLayer(layer):
                continue
            if abs(p.GetPosition().x - c.x) > pcbnew.FromMM(6) or abs(p.GetPosition().y - c.y) > pcbnew.FromMM(6):
                continue
            if (ref, p.GetNumber()) in THERMAL and v.GetNetname() == "GND" == p.GetNetname():
                continue
            if p.GetEffectivePolygon(layer, pcbnew.ERROR_INSIDE).Collide(c, r):
                bad.append((v.GetNetname(), round(TO(c.x) - 10, 2), round(94 - TO(c.y), 2), f"{ref}.{p.GetNumber()}", p.GetNetname(),
                            "locked" if v.IsLocked() else "router/repair"))
for x in bad:
    print("  via-in-pad:", x)
print(f"VIA-IN-PAD: {len(bad)}")
sys.exit(1 if bad else 0)
