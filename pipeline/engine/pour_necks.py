"""Necks in a pour's fill that lead to copper joining nothing are trimmed, after the routing stage's last fill (pcb.py
runs it after the small-chip spokes at the route end and after the GND tidy).

KiCad's connection_width test flags a neck in a zone fill under the board's minimum connection width; necks.py finds
where it is (DRC names only the zone). The fill is cut at the neck, and each side is checked:
  - a side that holds none of the net's pads, vias or tracks on that layer (a finger of pour left between other nets'
    copper) is trimmed: a rule area that forbids zone fills only goes over it and the neck, so the next fill leaves
    them out;
  - a neck whose two sides still meet round the other way (a loop) is redundant: a disc of the rule over the neck alone;
  - a neck with the net's items on both sides is a real joint and stays (reported).
The rule area forbids fills only, so no router or check reads it as a keep-out for copper (power_patch.keepouts and
route_fr take rule areas that forbid tracks or vias; keepout_check finds no pour inside it after the fill). A round
that adds a DRC error or an unconnected item is put back. At most ROUNDS rounds; each neck is treated once.

cs_probe route 22 (2026-11-06): a 0.06 mm neck in the L1 GND pour above J8 pins 7 and 8, between the LEP_MISO and
LEP_CS leads, to a 0.13 mm2 finger with nothing on it: under the board's 0.127 mm minimum connection and the 0.09 mm
finest copper JLC makes on 6 and more layers.

    PCB_PROJECT=<board> python run.py pour_necks <board.kicad_pcb>   (KiCad's python; refills and saves the board; its
    .kicad_pro and .kicad_dru must sit beside it)"""
import math
import os
import shutil
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                        # noqa: E402
import chip_spokes as CS                                      # noqa: E402
import necks as NK                                            # noqa: E402
import netnames as NN                                         # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
ROUNDS = 4
MARGIN = 0.05        # mm: the rule reaches this far past the trimmed copper, into the clearance gap round it (other nets'
                     # copper is at least a class clearance, 0.1 mm or more, away), so the neck's own corners go too
CUT_MIN = 0.03       # mm: the cut's radius at the least (a neck's width can print as 0.0000 at a touching corner)
NAME = "pour_neck_trim"


def disc(x, y, r, n=24):
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for k in range(n):
        ps.Append(MM(x + r * math.cos(2 * math.pi * k / n)), MM(y + r * math.sin(2 * math.pi * k / n)))
    return ps


def piece_at(fill, pt):
    """The fill's outline (with its holes) that holds pt, or None."""
    for i in range(fill.OutlineCount()):
        one = pcbnew.SHAPE_POLY_SET()
        one.AddOutline(fill.Outline(i))
        for h in range(fill.HoleCount(i)):
            one.AddHole(fill.CHole(i, h))
        if one.Collide(pt, MM(0.01)):
            return one
    return None


def items_poly(b, net, lay, box):
    """The net's pads, vias and tracks on lay that reach into box, as one polygon set."""
    out = pcbnew.SHAPE_POLY_SET()
    err = MM(0.005)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net and p.IsOnLayer(lay) and box.Intersects(p.GetBoundingBox()):
                p.TransformShapeToPolygon(out, lay, 0, err, pcbnew.ERROR_INSIDE)
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) == net and t.IsOnLayer(lay) and box.Intersects(t.GetBoundingBox()):
            t.TransformShapeToPolygon(out, lay, 0, err, pcbnew.ERROR_INSIDE)
    return out


def holds_items(b, net, lay, part):
    bb = part.BBox()
    box = pcbnew.BOX2I(bb.GetPosition(), bb.GetSize())
    box.Inflate(MM(0.05))
    it = items_poly(b, net, lay, box)
    if not it.OutlineCount():
        return False
    x = pcbnew.SHAPE_POLY_SET(part)
    x.BooleanIntersection(it)
    return x.OutlineCount() > 0 and x.Area() > 0


def trim(b, net, lay, neck):
    """(kind, polygon the rule covers) for one neck of the net's fill on lay, or (kind, None) when it stays: 'finger'
    (the side beyond it joins nothing), 'loop' (its two sides meet round the other way), 'joint' (items on both sides),
    'none' (not in a fill of the net)."""
    w, (mx, my), _a, _c = neck
    pt = pcbnew.VECTOR2I(MM(mx), MM(my))
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != net or not z.IsOnLayer(lay) or \
                not z.HasFilledPolysForLayer(lay):
            continue
        piece = piece_at(z.GetFilledPolysList(lay), pt)
        if piece is None:
            continue
        r = max(w, CUT_MIN)
        cut = pcbnew.SHAPE_POLY_SET(piece)
        cut.BooleanSubtract(disc(mx, my, r))
        parts = []
        for i in range(cut.OutlineCount()):
            one = pcbnew.SHAPE_POLY_SET()
            one.AddOutline(cut.Outline(i))
            for h in range(cut.HoleCount(i)):
                one.AddHole(cut.CHole(i, h))
            if one.Collide(pt, MM(r + 0.01)):
                parts.append(one)
        if len(parts) < 2:
            rule = disc(mx, my, r + MARGIN)
            return "loop", rule
        dead = [p for p in parts if not holds_items(b, net, lay, p)]
        if not dead or len(dead) == len(parts):
            return "joint", None
        rule = disc(mx, my, r + MARGIN)
        for p in dead:
            q = pcbnew.SHAPE_POLY_SET(p)
            q.Inflate(MM(MARGIN), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.005))
            rule.BooleanAdd(q)
        return "finger", rule
    return "none", None


def add_rule(b, lay, poly, k):
    """A rule area on lay over poly (each outline its own, holes left out) that forbids zone fills only."""
    for i in range(poly.OutlineCount()):
        z = pcbnew.ZONE(b)
        ls = pcbnew.LSET()
        ls.AddLayer(lay)
        z.SetLayerSet(ls)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowVias(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetZoneName(f"{NAME}_{k}")
        z.Outline().AddOutline(poly.Outline(i))
        b.Add(z)


def counts(drc):
    err = sum(1 for v in drc.get("violations", []) if v["severity"] == "error")
    cw = sum(1 for v in drc.get("violations", []) if v["type"] == "connection_width")
    return err, len(drc.get("unconnected_items", [])), cw


def main(path):
    drc = CS.refill_drc(path)
    err0, un0, cw0 = counts(drc)
    done, kept, n = set(), [], 0
    for rnd in range(ROUNDS):
        b = load_board(path)
        found = NK.for_violations(b, path, [v for v in drc.get("violations", []) if v["type"] == "connection_width"])
        new = []
        for _v, net, lay, neck in found:
            key = (net, lay, round(neck[1][0], 2), round(neck[1][1], 2))
            if key in done:
                continue
            done.add(key)
            kind, rule = trim(b, net, lay, neck)
            where = f"{net} on {b.GetLayerName(lay)} {neck[0]:.3f} mm at ({neck[1][0]:.2f}, {neck[1][1]:.2f})"
            if rule is None:
                if kind != "none":
                    kept.append(f"{where} ({kind})")
                continue
            new.append((lay, rule, f"{where} ({kind})"))
        if not new:
            break
        backup = path + ".pour_necks"
        shutil.copyfile(path, backup)
        for lay, rule, _w in new:
            n += 1
            add_rule(b, lay, rule, n)
        save_board(path, b)
        d2 = CS.refill_drc(path)
        e2, u2, _c2 = counts(d2)
        if e2 > err0 or u2 > un0:
            shutil.copyfile(backup, path)
            os.remove(backup)
            n -= len(new)
            print(f"pour necks: round {rnd + 1} put back ({e2} DRC errors, {u2} unconnected, was {err0} and {un0}): "
                  + "; ".join(w for _l, _r, w in new))
            break
        os.remove(backup)
        drc = d2
        for _l, _r, w in new:
            print(f"  trimmed: {w}")
    _e, _u, cw = counts(drc)
    print(f"pour necks: {n} trim(s); connection-width warnings {cw0} -> {cw}"
          + (f"; kept (joints): {'; '.join(kept)}" if kept else ""))


if __name__ == "__main__":
    main(sys.argv[1])
