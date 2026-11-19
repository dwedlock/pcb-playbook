"""Repair a DRC json: python repair.py drc.json [board.kicad_pcb]. Exit 0 always; prints the number of joins.

1. Open connections named in the report are joined (patch_route.repair_from_drc).
2. Stand-alone GND stitching vias (no track attached, not locked) that the report names in a clearance, hole-clearance,
   hole-to-hole or short violation are deleted: they are optional, and the stitcher can place them too close to copper the
   router laid afterwards.
3. Unlocked vias the report calls dangling (connected on one layer or none) are deleted: they carry nothing. Locked ones are
   pre-routed escapes the autorouter did not pick up; the join starts from them on L3/L4.
"""
import json
import math
import sys

import pcbnew
import patch_route

TO = pcbnew.ToMM
path = sys.argv[2] if len(sys.argv) > 2 else __import__("route").PCB
b = pcbnew.LoadBoard(path)

rep = json.load(open(sys.argv[1], encoding="utf-8"))
spots = []
dangling = []          # vias connected on one layer or none carry nothing (e.g. a strip via over a gap in the L5 region)
for v in rep.get("violations", []):
    if v.get("type") == "via_dangling":
        dangling += [(it["pos"]["x"], it["pos"]["y"]) for it in v.get("items", []) if it.get("description", "").startswith("Via")]
for v in rep.get("violations", []):
    if v.get("severity") != "error" or v.get("type") not in ("clearance", "hole_clearance", "hole_to_hole", "shorting_items"):
        continue
    for it in v.get("items", []):
        if it.get("description", "").startswith("Via [GND]"):
            spots.append((it["pos"]["x"], it["pos"]["y"]))
ends = set()
for t in b.GetTracks():
    if t.GetClass() == "PCB_TRACK":
        for pt in (t.GetStart(), t.GetEnd()):
            ends.add((round(TO(pt.x), 2), round(TO(pt.y), 2)))
dropped = 0
for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND" and not t.IsLocked()]:
    x, y = TO(v.GetPosition().x), TO(v.GetPosition().y)
    if not any(math.hypot(x - sx, y - sy) < 0.05 for sx, sy in spots):
        continue
    if any(abs(x - ex) < 0.06 and abs(y - ey) < 0.06 for ex, ey in ends):
        continue                      # a fan-out via with its stub: not optional
    b.Delete(v)
    dropped += 1
if dropped:
    print("dropped", dropped, "stand-alone GND stitching vias that violated clearance")
nd = 0
for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and not t.IsLocked()]:   # locked = pre-routed escape: the join
    x, y = TO(v.GetPosition().x), TO(v.GetPosition().y)                                     # below can still start from it
    if any(math.hypot(x - sx, y - sy) < 0.02 for sx, sy in dangling):
        b.Delete(v)
        nd += 1
if nd:
    print("dropped", nd, "dangling vias")
dropped += nd

n = patch_route.repair_from_drc(b, sys.argv[1])
if n or dropped:
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
print("repair joins:", n + dropped)
