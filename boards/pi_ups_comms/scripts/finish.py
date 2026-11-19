"""Finishing pass on a routed board: power corridors + stitching vias, refill zones, save. Idempotent."""
import math
import sys
import pcbnew
from design import ROLE
from gen_pcb import BX0, BY0, K, ME_ANT_KEEP
import power_pours as pp
from route import PCB, GNSS, ME_KEEP, HEAT_K
import patch_route

b = pcbnew.LoadBoard(PCB)
# labels: replace early-draft silk texts that overlapped pads/outlines (gen_pcb.py has the corrected ones for a full regeneration)
import gen_pcb
stale = [d for d in b.GetDrawings() if d.GetClass() == "PCB_TEXT" and (d.GetText() in ("GNSS", "PACK 2S", "12V IN", "LORA 915", "mother_hat rev A", "Pi UPS + Comms rev A", "FIT J1 OR J8") or d.GetText().startswith(("6L 1.6mm", "12V in ", "I2C1 BQ25798", "I2C:", "Pi UPS")))]
for d in stale:
    b.Delete(d)
gen_pcb.text(b, "12V IN", 9.255, 19.0, size=0.8, rot=90)    # inside J8's outline above J1: J1 builds see it
gen_pcb.text(b, "PACK", 3.3, 33.9, size=0.8)                # beside J2, clear of TP6
gen_pcb.text(b, "LORA 915", 61.8, 59.2, size=0.8)            # below J7's pads, clear of the ME25LS03 test-pad labels
gen_pcb.text(b, "Pi UPS + Comms rev B", 25.0, 9.0, layer=pcbnew.B_SilkS, size=1.0)
gen_pcb.text(b, "I2C: INA 40 AS 01 GNSS 42", 25.0, 11.4, layer=pcbnew.B_SilkS, size=0.8)     # rev B: the BQ24133 has no I2C
gen_pcb.text(b, "12V in  5.1V out  2S pack", 25.0, 13.3, layer=pcbnew.B_SilkS, size=0.8)
print("replaced", len(stale), "stale silk labels")
# J7 (SMA) lost its pin-1 triangle in the library copy (build_footprints.sma_edge_no_bottom_paste); drop it from a board placed
# before that change too, so board and library stay identical
j7 = next(f for f in b.GetFootprints() if f.GetReference() == ROLE["j_lora"])
for g in [g for g in j7.GraphicalItems() if g.GetLayer() == pcbnew.F_SilkS and g.GetClass() == "PCB_SHAPE"]:
    j7.Remove(g)
# bench test-pad labels, redrawn with the unambiguity rule, then the reference designators placed round them (as gen_pcb does)
import test_pads
from silk import place_refs
test_pads.labels(b)
place_refs(b)
pp.clear_previous(b)

MM = pcbnew.FromMM
TO = pcbnew.ToMM


def kx(x, y):
    return BX0 + x, BY0 + gen_pcb.H - y


def add_track(net, pts, width, layer=pcbnew.F_Cu):
    ni = b.FindNet(net)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        (ax, ay), (cx, cy) = kx(x0, y0), kx(x1, y1)
        t.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay))); t.SetEnd(pcbnew.VECTOR2I(MM(cx), MM(cy)))
        t.SetWidth(MM(width)); t.SetNet(ni); t.SetLayer(layer)
        b.Add(t)


# 1. mounting-hole pads 4.3 mm: the right-hand hole's pad crowded the camera notch edge (0.3 mm copper-to-edge rule)
for fp in b.GetFootprints():
    if fp.GetReference().startswith("H"):
        for p in fp.Pads():
            p.SetSize(pcbnew.VECTOR2I(MM(4.3), MM(4.3)))

# 2. LoRa antenna line on F.Cu only (Freerouting hopped it through L3/L4): R33.2 -> 45 deg -> down x=59.2 -> SMA centre pad
rf_net = "/LR_ANT_M"
for t in [t for t in b.GetTracks() if t.GetNetname() == rf_net]:
    b.Delete(t)
# J7's centre pad spans x 59.92..65.0 (flush with the edge); the line enters it along y = 68.0
RF_PATH = [(54.23, 76.24), (54.23, 76.75), (57.4, 76.75), (59.2, 74.95), (59.2, 68.8), (60.0, 68.0), (61.5, 68.0)]
add_track(rf_net, RF_PATH, 0.16)
print("LoRa RF path rebuilt on F.Cu:", len(RF_PATH) - 1, "segments")

# 3. drop stand-alone GND vias (stitching / heat) that sit too close to the outline (rounded corners, notches)
ends = set()
for t in b.GetTracks():
    if t.GetClass() == "PCB_TRACK":
        for pt in (t.GetStart(), t.GetEnd()):
            ends.add((round(TO(pt.x), 2), round(TO(pt.y), 2)))
pruned = 0
for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]:
    x, y = TO(v.GetPosition().x) - BX0, gen_pcb.H - (TO(v.GetPosition().y) - BY0)
    alone = not any(abs(round(TO(v.GetPosition().x), 2) - ex) < 0.06 and abs(round(TO(v.GetPosition().y), 2) - ey) < 0.06 for ex, ey in ends)
    if alone and v.GetNetname() == "GND" and not gen_pcb.inside_board(x, y, 0.85):
        b.Delete(v); pruned += 1
print("pruned", pruned, "stand-alone vias too close to the outline")

# 3b. unlocked vias crowding a locked (pre-routed) via: older fan-out runs did not see pre-routed vias. Drop the unlocked via
#     and the unlocked stubs that end on it (the pre-route already connects that pad).
locked = [v for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and v.IsLocked()]
crowd = []
for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and not t.IsLocked()]:
    for lv in locked:
        d = math.hypot(TO(v.GetPosition().x - lv.GetPosition().x), TO(v.GetPosition().y - lv.GetPosition().y))
        if d - (TO(v.GetDrillValue()) + TO(lv.GetDrillValue())) / 2 < 0.25:
            crowd.append(v)
            break
for v in crowd:
    vx, vy = TO(v.GetPosition().x), TO(v.GetPosition().y)
    for t in [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and not t.IsLocked() and t.GetNetname() == v.GetNetname()]:
        if any(abs(TO(p.x) - vx) < 0.01 and abs(TO(p.y) - vy) < 0.01 for p in (t.GetStart(), t.GetEnd())):
            b.Delete(t)
    b.Delete(v)
print("removed", len(crowd), "unlocked vias crowding pre-routed vias")

for fp_ in b.GetFootprints():        # solid zone connection: the charger and buck QFN GND pads (heat, TI) and the through-hole power connectors/header
    if fp_.GetReference() in (ROLE["u_chg"], ROLE["u_buck"], ROLE["u_efuse"], ROLE["j_vin"], ROLE["j_vin_tb"], ROLE["j_bat"], ROLE["j_pi"]):
        fp_.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    if fp_.GetReference() == ROLE["j_pi"]:
        # Pi header: no pads on inner layers where a pin has no connection. A 1.7 mm pad flashed on every layer left 0.35 mm
        # channels between pins; with only the 1.0 mm drill + clearance they open to ~1 mm (+3V3_H / +5V L5 feeds, L5 review F1/F2)
        for p in fp_.Pads():
            p.SetUnconnectedLayerMode(pcbnew.UNCONNECTED_LAYER_MODE_REMOVE_EXCEPT_START_AND_END)

pp.add_power_pours(b)
added, removed, problems = gen_pcb.add_bl_antenna_keepout(b)      # 2026-10-02: board routed before the keep-out existed
print(f"BL5340PA antenna keep-out: {added} rule areas added, {removed} GND stitching vias removed" + (f", NOT CLEAR: {problems}" if problems else ""))
if problems:
    sys.exit("BL5340PA antenna keep-out holds tracks or non-GND vias: reroute them first")
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
if patch_route.stitch_gnd_islands(b):        # GND pour islands that touch a pad but no via/plane
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.BuildConnectivity()
print("unconnected after finishing:", b.GetConnectivity().GetUnconnectedCount(False))
pcbnew.SaveBoard(PCB, b)
print("saved", PCB)
