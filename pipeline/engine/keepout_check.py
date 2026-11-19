"""Gate B keep-out check (list 11 item 21, list 12 items 15, 22, 26 and 27): every copper item on the board (tracks,
vias, zone fills) against
  - the rule areas and the placement keep-out boxes (power_patch.keepouts: pin escape lanes, the nRF match zone, antenna
    strips, label spots, bottom-part keep-outs), each with its allow set: copper of an allowed pad's net may lie
    anywhere in that box (its stub and via are what the tools put there); any other net's copper in a box fails;
  - every rule area (the board's and each footprint's own) that forbids copper pour: no zone fill inside it (J3/J4/J9/
    J11's own areas on cs_core);
  - every mounting hole's screw head (its footprint's Cmts.User circle): no non-GND copper inside it on either face;
  - placement.DEAD_PADS (cs_io J1.11-13, which carry the core's rails through the cable): no GND fill within
    placement.DEAD_PAD_CLEAR - 0.01 mm of them.
Writes keepout_boxes.json (with the board's approval hash, the counts of boxes, rule areas and holes and a hash of
placement.KEEPOUT_BOXES, for gate_b_record.py) into gateB/, or into KEEPOUT_OUT when set (run_route*.sh: route/), and
exits 1 on any item.

    <kicad python> keepout_check.py [board.kicad_pcb]      (cs_io: python run.py keepout_check)"""
import json
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                                  # noqa: E402
from kio import load_board                                     # noqa: E402
import netnames as NN                                          # noqa: E402
import power_patch as PP                                       # noqa: E402
import power_stage as PS                                       # noqa: E402

MM, TO = pcbnew.FromMM, pcbnew.ToMM


def pour_rule_violations(b):
    """Zone fills inside a rule area (the board's or a footprint's own) that forbids copper pour, on its layers."""
    areas = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowZoneFills()]
    for fp in b.GetFootprints():
        areas += [z for z in fp.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowZoneFills()]
    out = []
    for a in areas:
        owner = a.GetParentFootprint().GetReference() if a.GetParentFootprint() else "board"
        for z in b.Zones():
            if z.GetIsRuleArea():
                continue
            for l in z.GetLayerSet().Seq():
                if not a.IsOnLayer(l) or not z.HasFilledPolysForLayer(l):
                    continue
                c = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l))
                c.BooleanIntersection(a.Outline())
                if c.OutlineCount() and c.Area() > MM(0.01) ** 2:
                    bb = c.BBox()
                    out.append(dict(area=owner, net=NN.bare(z.GetNetname()), layer=b.GetLayerName(l),
                                    x=round(TO(bb.Centre().x) - PS.BX0, 3), y=round(PS.BY0 + PS.H - TO(bb.Centre().y), 3),
                                    mm2=round(c.Area() / 1e12, 4)))
    return out, len(areas)


def dead_pad_violations(b):
    """GND fill closer than DEAD_PAD_CLEAR - 0.01 mm to a placement.DEAD_PADS pad (list 12 item 15)."""
    dead, clr = getattr(PS.PL, "DEAD_PADS", ()), getattr(PS.PL, "DEAD_PAD_CLEAR", 0.5)
    if not dead:
        return [], 0
    from design import ROLE
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    out = []
    for role, num in dead:
        p = next(q for q in fps[ROLE[role]].Pads() if q.GetNumber() == num)
        for z in b.Zones():
            if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != "GND":
                continue
            for l in z.GetLayerSet().Seq():
                if not p.IsOnLayer(l) or not z.HasFilledPolysForLayer(l):
                    continue
                ring = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ring, l, MM(clr - 0.01), MM(0.002), pcbnew.ERROR_INSIDE)
                ring.BooleanIntersection(z.GetFilledPolysList(l))
                if ring.OutlineCount() and ring.Area() > MM(0.001) ** 2:
                    out.append(dict(pad=f"{fps[ROLE[role]].GetReference()}.{num}", layer=b.GetLayerName(l),
                                    mm2=round(ring.Area() / 1e12, 5)))
    return out, len(dead)


def main(path):
    b = load_board(path)
    keep = PP.keepouts(b)
    bad = PP.box_violations(b, keep)
    heads = PP.head_violations(b)            # list 11 item 14: no non-GND copper under a screw head, either face
    pours, n_pour_areas = pour_rule_violations(b)
    dead, n_dead = dead_pad_violations(b)
    holes = PP.screw_heads(b)
    import canon
    ok = not bad and not heads and not pours and not dead
    out = dict(board=PP.BOARD, approval_sha256=canon.approval_hash(path), ok=ok,
               boxes=sum(1 for k in keep if k[8] == "box"), rule_areas=sum(1 for k in keep if k[8] == "rule"),
               keepout_boxes_sha256=canon.keepout_boxes_sha(PS.PL), holes=len(holes), pour_rule_areas=n_pour_areas, dead_pads=n_dead,
               dead_pad_clear_mm=getattr(PS.PL, "DEAD_PAD_CLEAR", None),
               violations=[dict(kind=k, net=n, layer=l, x=round(x - PS.BX0, 3), y=round(PS.BY0 + PS.H - y, 3), box=t)
                           for k, n, l, x, y, t in bad],
               screw_heads=[dict(hole=h, r_mm=r) for h, _, _, r in holes],
               head_violations=[dict(hole=h, item=k, net=n, overlap_mm=d) for h, k, n, d in heads],
               pour_rule_violations=pours, dead_pad_violations=dead)
    od = os.environ.get("KEEPOUT_OUT") or os.path.join(PS.PRJ, "gateB")
    os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "keepout_boxes.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    print(f"keep-out boxes: {'PASS' if not bad else f'FAIL, {len(bad)} item(s)'} ({out['boxes']} boxes, "
          f"{out['rule_areas']} rule areas); screw heads: {'PASS' if not heads else f'FAIL, {len(heads)} item(s)'} "
          f"({len(holes)} holes); pours in no-pour areas: {'PASS' if not pours else f'FAIL, {len(pours)}'} "
          f"({n_pour_areas} areas)" + (f"; dead pads: {'PASS' if not dead else f'FAIL, {len(dead)}'} ({n_dead} pads, "
                                       f"{out['dead_pad_clear_mm']} mm)" if n_dead else ""))
    for v in out["violations"][:25]:
        print(f"  {v['box']}: {v['kind']} {v['net']} {v['layer']} at ({v['x']}, {v['y']})")
    for v in out["head_violations"][:25]:
        print(f"  screw head {v['hole']}: {v['item']} {v['net']} ({v['overlap_mm']} mm inside)")
    for v in pours[:25]:
        print(f"  no-pour area of {v['area']}: {v['net']} fill on {v['layer']} at ({v['x']}, {v['y']}), {v['mm2']} mm2")
    for v in dead[:25]:
        print(f"  dead pad {v['pad']}: GND fill within {out['dead_pad_clear_mm']} mm on {v['layer']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else PS.DST))
