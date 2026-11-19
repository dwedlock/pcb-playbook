"""Gate B, last step: (1) remove any unlocked power track/via the DRC flags for clearance (the grid routers'), then
(2) for each power/ground pair still open, add a small copper pour of that net on the layer both ends share (L1 or L6),
covering the two ends plus a margin. KiCad's zone fill keeps every clearance and connects the pads it reaches; pours get
unique priorities (no same-priority overlaps). This is how the packed power clusters (input eFuses, battery path,
charger) get their wide copper. Run with KiCad's python after power_join.py; runs its own DRC."""
import json
import os
import re
import subprocess
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import netnames as NN  # '/NAME' vs 'NAME' (list 4 item 6)
import power_patch as PP
from power_patch import POWER

TO, MM = pcbnew.ToMM, pcbnew.FromMM
PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = PP.PCB
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
CLI = toolpaths.kicad_cli()
MARGIN = 0.8
MAX_SPAN = 14.0       # mm: longer gaps are not poured (they need a deliberate route; listed in the gate B package)


def drc(power_only=False):
    """Full DRC (clean() reads its violations), or with power_only the DRC of a copy with only the power nets on their
    nets (pours() reads its unconnected pairs: the full list stops at 499 items, power_patch.drc_nets)."""
    tmp = os.path.join(PRJ, "gateB", "_pour_drc.json")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    if power_only:
        j = PP.drc_nets(PCB, POWER, tmp)
    else:
        subprocess.run([CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", tmp, PCB], capture_output=True)
        j = json.load(open(tmp, encoding="utf-8"))
    os.remove(tmp)
    return j


INNER = "inner"      # layer_of: an end on an inner layer (an L5 island): an outer-layer pour cannot reach it


def layer_of(desc, names=None):
    """None for an end on every layer (via, through-hole pad); the outer layer of a pad/track/pour; INNER for an item on
    an inner layer (list 7 item 10.7: a 'Zone ... on L5_Power_Islands' end used to map to F.Cu)."""
    if desc.startswith("Via") or "PTH" in desc:
        return None
    if names and " on " in desc:
        lay = names.get(desc.rsplit(" on ", 1)[1].split(",")[0].strip())
        if lay is not None:
            return lay if lay in (pcbnew.F_Cu, pcbnew.B_Cu) else INNER
    return pcbnew.B_Cu if "_Bottom" in desc else pcbnew.F_Cu


def spot(t):
    """A track item for the step's log: kind, net and position (KiCad frame, mm)."""
    via = t.GetClass() == "PCB_VIA"
    p = t.GetPosition() if via else t.GetStart()
    return f"{'via' if via else 'track'} {NN.bare(t.GetNetname())} at ({TO(p.x):.3f}, {TO(p.y):.3f})"


def clean(b, j):
    """Delete the grid routers' power tracks/vias named in clearance/shorting/hole errors (they are ours: placement had
    no copper). A hole-to-hole pair loses one via only (list 7 item 10.1): the later gate B power via, never the VIPPO
    vias in the nRF54 exposed pad. Items are matched by their DRC uuid.

    Locked copper never goes (cs_probe 2026-11-15, gate B 50411cd2). The via arrays, trunks, pin escapes and the decap
    and local links are locked as they are laid, each against an exact check, so in a flagged pair it is the grid
    router's item (fan-out, patch, join: unlocked until lock_all) that is in the wrong place. This step used to take
    both, locked or not, and its log held a count only: it took USB-C OUT's third 0.8 mm array via off, flagged with a
    pad the arrays step had laid it too close to (power_links.local_violations, mended the same day), and with it three
    leads of the socket's other array and a ground lead. A pair with no unlocked power item keeps its DRC error, which
    stops the gate B summary.

    Returns (what went, the locked items spared), one line an item."""
    ours = {t.m_Uuid.AsString(): t for t in b.GetTracks()}
    # in the route tail (pcb.py sets ROUTE_KEEPOUTS_ON) the approved gate B copper never goes: the routing-stage item
    # it clashes with does (drc_clear). cs_probe route 4 lost a gate B GND via here and the end check stopped the stage
    if os.environ.get("ROUTE_KEEPOUTS_ON") == "1":
        gb = os.path.join(PRJ, "gateB", f"{PP.BOARD}_power.kicad_pcb")
        if os.path.exists(gb):
            approved = {t.m_Uuid.AsString() for t in load_board(gb).GetTracks()}
            ours = {u: t for u, t in ours.items() if u not in approved}
    ep = [p for fp in b.GetFootprints() for p in fp.Pads() if PP.vippo_pad(p)]
    gone, kept = {}, {}
    for v in j["violations"]:
        if v["severity"] != "error" or v["type"] not in ("clearance", "shorting_items", "hole_clearance", "items_not_allowed",
                                                          "hole_to_hole"):
            continue
        cands, locked = [], []
        for it in v["items"]:
            m = re.search(r"\[([^\]]*)\]", it["description"])
            net = NN.bare(m.group(1) if m else "")
            t = ours.get(it.get("uuid", ""))
            if t is not None and (it["description"].startswith("Track") or it["description"].startswith("Via")) and net in POWER:
                if t.IsLocked():
                    locked.append(t)
                elif not (t.GetClass() == "PCB_VIA" and any(p.HitTest(t.GetPosition()) for p in ep)):
                    cands.append(t)
        if v["type"] == "hole_to_hole":
            cands = cands[-1:]                 # one of the two drills is enough
        for t in cands:
            gone.setdefault(t.m_Uuid.AsString(), f"{spot(t)} ({v['type']})")
        for t in locked:
            kept.setdefault(t.m_Uuid.AsString(), f"{spot(t)} ({v['type']}: " +
                            (f"the {spot(cands[0])} went" if cands else "no unlocked power item in the pair, the error stays") + ")")
    for u in gone:
        b.Delete(ours[u])
    return list(gone.values()), [ln for u, ln in kept.items() if u not in gone]


def pours(b, j):
    from escapes import escape_boxes
    ESC = escape_boxes(b)
    names = {}
    for l in b.GetEnabledLayers().CuStack():
        names[b.GetLayerName(l)] = l
        names[b.GetStandardLayerName(l)] = l
    prio = 200
    made = 0
    skipped = []
    for u in j.get("unconnected_items", []):
        its = u["items"]
        m = re.search(r"\[([^\]]*)\]", its[0]["description"])
        net = NN.bare(m.group(1) if m else "")
        if net not in POWER or len(its) != 2 or net == "GND":
            continue
        (ax, ay), (cx, cy) = (its[0]["pos"]["x"], its[0]["pos"]["y"]), (its[1]["pos"]["x"], its[1]["pos"]["y"])
        if max(abs(ax - cx), abs(ay - cy)) > MAX_SPAN:
            skipped.append(f"{net} ({abs(ax - cx):.0f} x {abs(ay - cy):.0f} mm)")
            continue
        la, lc = layer_of(its[0]["description"], names), layer_of(its[1]["description"], names)
        if INNER in (la, lc):
            skipped.append(f"{net} (an end on an inner layer)")
            continue
        layer = la or lc or pcbnew.F_Cu
        if la and lc and la != lc:
            skipped.append(f"{net} (ends on different sides)")
            continue
        z = pcbnew.ZONE(b)
        z.SetLayer(layer)
        z.SetNet(NN.find(b, net))
        z.SetZoneName(f"pour:{net}")
        z.SetAssignedPriority(prio); prio += 1
        z.SetLocalClearance(MM(0.2)); z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline(); o.NewOutline()
        x0, y0, x1, y1 = min(ax, cx) - MARGIN, min(ay, cy) - MARGIN, max(ax, cx) + MARGIN, max(ay, cy) + MARGIN
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.Append(MM(x), MM(y))
        for ex0, ey0, ex1, ey1, en, elay in ESC:      # keep signal pin escape channels out of the pour
            if layer in elay and en != net and ex1 > x0 and ex0 < x1 and ey1 > y0 and ey0 < y1:
                cut = pcbnew.SHAPE_POLY_SET(); cut.NewOutline()
                for x, y in ((ex0 - 0.2, ey0 - 0.2), (ex1 + 0.2, ey0 - 0.2), (ex1 + 0.2, ey1 + 0.2), (ex0 - 0.2, ey1 + 0.2)):
                    cut.Append(MM(x), MM(y))
                o.BooleanSubtract(cut)
        if not o.OutlineCount():
            continue
        b.Add(z)
        made += 1
    return made, skipped


def main():
    b = load_board(PCB)
    gone, kept = clean(b, drc())
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    b = load_board(PCB)
    made, skipped = pours(b, drc(power_only=True))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    print(f"power pours: removed {len(gone)} flagged tracks/vias, added {made} pours; not poured: {skipped}")
    for ln in gone:
        print("  removed", ln)
    for ln in kept:
        print("  kept, locked:", ln)


if __name__ == "__main__":
    main()
