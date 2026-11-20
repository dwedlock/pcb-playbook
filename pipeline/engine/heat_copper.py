"""Heat copper for a hot part's tab (placement.HEAT_COPPER), laid at gate B after the rails are routed and before the GND
pours: for each entry a solid zone of the tab's net on each listed outer layer, over the board-frame rectangle, at a
priority above the GND pours (they fill round it), plus a via array that ties the layers' copper together. Each via
gets the exact check (power_patch.exact_violations: class clearances, hole to hole, no via in a pad) and is left out,
with a line in the log, where it fails; vias and zones are locked. The signal route keeps out of the filled copper
(route_fr.keepouts: a non-GND zone's fill is a keep-out in a signal pass).

    HEAT_COPPER = [(net, (x0, y0, x1, y1), ("F", "B"), [(x, y), ...], (via dia, drill), "why")]

Why (demo5v rev B, 2026-11-21): the DPAK pass transistor's tab had only its own pad and a 0.5 mm track; a DPAK burns
about 1.0 to 1.5 W before its copper passes 70 C and "the layout decides which" (gate P), so gate B gives the tab
copper on L1 and L4 joined by vias. A board without HEAT_COPPER is left untouched (not even saved).
Run with KiCad's python."""
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board               # noqa: E402
import netnames as NN                                # noqa: E402
import power_stage as PS                             # noqa: E402
import placement as PL                               # noqa: E402
from route_scripted import _via, _ok                 # noqa: E402

PRIORITY = 20         # above the GND pours (0) and gate B's link zones and pours, so they keep clear of the heat copper
LAYERS = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}


def main():
    spec = getattr(PL, "HEAT_COPPER", [])
    if not spec:
        print("heat copper: no placement.HEAT_COPPER, nothing to lay")
        return
    b = load_board(PS.DST)
    have = {z.GetZoneName() for z in b.Zones()}
    for k, (net, (x0, y0, x1, y1), sides, vias, size, why) in enumerate(spec):
        for side in sides:
            name = f"heat_{NN.bare(net)}_{side}_{k}"
            if name in have:
                continue
            z = PS.add_zone(b, LAYERS[side], net, PS.rect_ps(x0, y0, x1, y1), PRIORITY + k, name, clearance=0.2,
                            full=True)
            z.SetLocked(True)
        laid, left = 0, []
        for x, y in vias:
            kx, ky = PS.K(x, y)
            if any(t.GetClass() == "PCB_VIA" and abs(pcbnew.ToMM(t.GetPosition().x) - kx) < 0.01 and
                   abs(pcbnew.ToMM(t.GetPosition().y) - ky) < 0.01 for t in b.GetTracks()):
                laid += 1
                continue
            v = _via(b, net, kx, ky, size)
            bad = _ok(b, [v], net, [])
            if bad:
                b.Delete(v)
                left.append(f"({x}, {y}): {bad[0]}")
                continue
            v.SetLocked(True)
            laid += 1
        print(f"heat copper {NN.bare(net)}: zones on {', '.join(s + '.Cu' for s in sides)} over ({x0}, {y0})-({x1}, {y1}); "
              f"{laid} of {len(vias)} vias ({why})")
        for ln in left:
            print("  via left out", ln)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    for z in b.Zones():
        if z.GetZoneName().startswith("heat_"):
            area = sum(pcbnew.ToMM(pcbnew.ToMM(z.GetFilledPolysList(l).Area())) for l in z.GetLayerSet().CuStack())
            print(f"  {z.GetZoneName()}: {area:.0f} mm2 filled")
    save_board(PS.DST, b)
    print("saved", PS.DST)


if __name__ == "__main__":
    main()
