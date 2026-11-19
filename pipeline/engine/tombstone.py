"""IPC check 2, small-chip thermal balance (tombstoning; IPC-7351 / IPC-7352 land guidance; docs/11-ipc-rules.md,
the owner 2026-11-03): a 0402 or 0201 chip whose two pads meet different copper heats unevenly in reflow, and the pad that
melts first can stand the part on its end. A pad is HEAVY when a same-net zone fill on its layer covers the pad's
centre and the pad joins that zone solid (its own setting, else its footprint's, else the zone's: pour-first GND
joins SMD pads solid), or a via sits in it; it is LIGHT when it meets a track, or the pour through thermal spokes
(chip_spokes.py, the fix). A pad chip_spokes.py had to set back to solid (its spokes were blocked) is listed as
"spokes blocked" for the review sheet, not failed: the alternative is an open pad. The check fails each chip with one heavy and one
light pad, unless board.py IPC_ACCEPT["tombstone"] lists it ("C12", the owner's reason). It reads the fills stored in
the board, so run it after the last refill. board.py IPC_CHECKS = "report" prints without failing.

    PCB_PROJECT=<board> python run.py tombstone <board.kicad_pcb> [out dir]     (KiCad's python; writes tombstone.json)
"""
import json
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board                                    # noqa: E402
import ipc_rules as IPC                                       # noqa: E402

TO = pcbnew.ToMM


SOLID = (pcbnew.ZONE_CONNECTION_FULL, pcbnew.ZONE_CONNECTION_THT_THERMAL)     # an SMD pad joins these solid


def joins_solid(p, z):
    c = p.GetLocalZoneConnection()
    if c == pcbnew.ZONE_CONNECTION_INHERITED:
        c = p.GetParentFootprint().GetLocalZoneConnection()
    if c == pcbnew.ZONE_CONNECTION_INHERITED:
        c = z.GetPadConnection()
    return c in SOLID


def heavy(b, p, fills, vias):
    """'pour' (a same-net fill covers the pad centre and joins it solid), 'via' (a via in the pad), else ''."""
    lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
    c = p.GetPosition()
    for z, poly in fills.get((lay, p.GetNetCode()), []):
        if poly.Contains(pcbnew.VECTOR2I(c.x, c.y)) and joins_solid(p, z):
            return "pour"
    shape = p.GetEffectiveShape(lay)
    for v in vias.get(p.GetNetCode(), []):
        if p.GetBoundingBox().Intersects(v.GetBoundingBox()) and \
                shape.Collide(pcbnew.SHAPE_SEGMENT(v.GetPosition(), v.GetPosition(), v.GetWidth(lay)), 0):
            return "via"
    return ""


def main(path, out_dir):
    if IPC.mode() == "off":
        print("tombstone: off (board.py IPC_CHECKS = 'off')")
        return 0
    b = load_board(path)
    fills = {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(lay) and z.HasFilledPolysForLayer(lay):
                fills.setdefault((lay, z.GetNetCode()), []).append((z, z.GetFilledPolysList(lay)))
    vias = {}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias.setdefault(t.GetNetCode(), []).append(t)
    chips, fails, acc, spokes, blocked = 0, [], {}, 0, []
    for fp in b.GetFootprints():
        if not IPC.is_small_chip(fp, pcbnew):
            continue
        chips += 1
        pads = IPC.chip_pads(fp, pcbnew)
        spokes += sum(p.GetLocalZoneConnection() == pcbnew.ZONE_CONNECTION_THERMAL for p in pads)
        h = [heavy(b, p, fills, vias) for p in pads]
        if bool(h[0]) == bool(h[1]):
            continue
        ref = fp.GetReference()
        hp = pads[0] if h[0] else pads[1]
        if hp.GetLocalZoneConnection() == pcbnew.ZONE_CONNECTION_FULL and h[0] + h[1] == "pour":
            blocked.append(ref)                 # chip_spokes.py set it back to solid: its spokes were blocked
            continue
        why = IPC.accepted("tombstone", ref)
        if why:
            acc[ref] = why
            continue
        lp = pads[1] if h[0] else pads[0]
        fails.append(dict(ref=ref, heavy_pad=f"{hp.GetNumber()} ({hp.GetNetname()}, {h[0] or h[1]})",
                          light_pad=f"{lp.GetNumber()} ({lp.GetNetname()})",
                          x=round(TO(fp.GetPosition().x), 2), y=round(TO(fp.GetPosition().y), 2),
                          layer=b.GetLayerName(fp.GetLayer())))
    out = dict(board=os.path.basename(path), check="IPC check 2: small-chip thermal balance", mode=IPC.mode(),
               small_chips=chips, pads_on_spokes=spokes, unbalanced=fails, spokes_blocked=blocked, accepted=acc,
               ok=not fails or IPC.mode() != "enforce")
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "tombstone.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    print(f"tombstone (IPC-7351 thermal balance): {IPC.verdict(fails)} ({chips} chips of 0402 or smaller, "
          f"{spokes} pads on spokes; {len(fails)} with one end in solid copper"
          + (f": {[f['ref'] for f in fails[:15]]}{' ...' if len(fails) > 15 else ''}" if fails else "")
          + (f"; spokes blocked, left solid (review sheet): {blocked}" if blocked else "")
          + (f"; accepted {sorted(acc)}" if acc else "")
          + ("; fix: chip_spokes.py before the pours are filled" if fails else "") + ")")
    return IPC.exit_code(fails)


if __name__ == "__main__":
    pcb = sys.argv[1]
    sys.exit(main(pcb, sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(pcb)), "gateB")))
