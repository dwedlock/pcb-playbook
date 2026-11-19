"""cs_io gate B (list 10 item 10): the isolation barrier, checked on the copper. FAIL if any copper of a host net (every
net outside the Isolation class, netless copper included) lies inside placement.VE_SIDE on its layer, or any copper at
all lies inside placement.BARRIER_STRIP (U6's pad-row gap, kept clear on both layers: the review session's call 2).
Copper = tracks, vias and zone fills (pads are gate A's). An item that only touches a region's edge passes (overlap area
under AREA_MIN). The regions are board-frame polygons in placement.py, not board rule areas, so the gate A compare is
unchanged; gnd_pour, route_fr and power_fanout keep out of them, and this check is what proves they did.
Writes ve_region.json (the board's approval hash and a hash of the region polygons) into gateB/, or into VE_REGION_OUT
when set (run_route_io.sh: route/); exit 1 on any violation. KiCad python, through run.py:
    python run.py ve_region_check [board.kicad_pcb]
A board without VE_SIDE passes with nothing to check (unless its board.py sets VE_REGIONS_REQUIRED)."""
import json
import math
import os
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                                  # noqa: E402
from kio import load_board                                     # noqa: E402
import netnames as NN                                          # noqa: E402
import placement as PL                                         # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BOARD = BC.NAME
AREA_MIN = 1e-4            # mm^2 of overlap below which an item only touches the region
LAYER = {"F": pcbnew.F_Cu, "In1": pcbnew.In1_Cu, "In2": pcbnew.In2_Cu, "B": pcbnew.B_Cu}   # list 14: cs_io inner layers
FM, TO = pcbnew.FromMM, pcbnew.ToMM


def poly(pts):
    s = pcbnew.SHAPE_POLY_SET()
    s.NewOutline()
    for x, y in pts:                                            # board frame -> KiCad page (gen_pcb.K)
        s.Append(FM(20.0 + x), FM(20.0 + PL.H - y))
    return s


def regions():
    """[(name, layer id, SHAPE_POLY_SET, host_only)]: VE_SIDE (host copper banned) and the strip (all copper banned)."""
    out = []
    for side, pts in getattr(PL, "VE_SIDE", {}).items():
        out.append((f"VE side {side}.Cu", LAYER[side], poly(pts), True))
    for side, (x0, x1, y0, y1) in getattr(PL, "BARRIER_STRIP", {}).items():
        out.append((f"barrier strip {side}.Cu", LAYER[side], poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), False))
    return out


def overlap(a, b):
    c = pcbnew.SHAPE_POLY_SET(a)
    c.BooleanIntersection(b)
    return c.Area() / 1e12                                      # nm^2 -> mm^2


_REGS = None
VE_NETS = {NN.bare(n) for n in PL.NETCLASSES.get("Isolation", {}).get("nets", [])}


def _regs():
    global _REGS
    if _REGS is None:
        _REGS = regions()
    return _REGS


def poly_blocked(net, ps, layer):
    """The tools' keep-out (list 10 item 10): True if copper `ps` (SHAPE_POLY_SET, KiCad nm) of `net` on `layer` would be
    host copper in the VE side or any copper in the barrier strip. Nothing is blocked on a board without them."""
    host = NN.bare(net) not in VE_NETS
    for _name, rl, rp, host_only in _regs():
        if rl == layer and (host or not host_only) and overlap(ps, rp) > AREA_MIN:
            return True
    return False


def item_blocked(it, net=None):
    """poly_blocked for a board item (track or via; a via on both outer layers)."""
    if not _regs():
        return False
    net = it.GetNetname() if net is None else net
    for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
        if it.IsOnLayer(lay):
            ps = pcbnew.SHAPE_POLY_SET()
            it.TransformShapeToPolygon(ps, lay, 0, FM(0.005), pcbnew.ERROR_INSIDE)
            if poly_blocked(net, ps, lay):
                return True
    return False


def seg_blocked(net, x0, y0, x1, y1, r, layer=None):
    """poly_blocked for a planned track (KiCad mm, half-width r) on `layer`, or a through via (x0 = x1, layer None)."""
    if not _regs():
        return False
    a = math.atan2(y1 - y0, x1 - x0)
    pts = [(x1 + r * math.cos(a + t), y1 + r * math.sin(a + t)) for t in [k * math.pi / 8 - math.pi / 2 for k in range(9)]]
    pts += [(x0 + r * math.cos(a + t), y0 + r * math.sin(a + t)) for t in [k * math.pi / 8 + math.pi / 2 for k in range(9)]]
    ps = pcbnew.SHAPE_POLY_SET()                     # the capsule (a disc for a via), 16 sides
    ps.NewOutline()
    for x, y in pts:
        ps.Append(FM(x), FM(y))
    return any(poly_blocked(net, ps, lay) for lay in ((pcbnew.F_Cu, pcbnew.B_Cu) if layer is None else (layer,)))


def items(b):
    """(kind, net, layer id, SHAPE_POLY_SET, position) of every track, via and zone fill."""
    for t in b.GetTracks():
        for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not t.IsOnLayer(lay):
                continue
            ps = pcbnew.SHAPE_POLY_SET()
            t.TransformShapeToPolygon(ps, lay, 0, FM(0.005), pcbnew.ERROR_INSIDE)
            p = t.GetPosition()
            yield ("via" if t.GetClass() == "PCB_VIA" else "track"), NN.bare(t.GetNetname()), lay, ps, p
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for lay in z.GetLayerSet().Seq():
            if lay in (pcbnew.F_Cu, pcbnew.B_Cu) and z.HasFilledPolysForLayer(lay):
                yield "zone fill", NN.bare(z.GetNetname()), lay, pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(lay)), z.GetPosition()


def check(b):
    """[(region, kind, net, overlap mm^2, board-frame x, y)] of every violation."""
    ve = VE_NETS
    regs = regions()
    bad = []
    for kind, net, lay, ps, p in items(b):
        for name, rl, rp, host_only in regs:
            if rl != lay or (host_only and net in ve):
                continue
            a = overlap(ps, rp)
            if a > AREA_MIN:
                bad.append((name, kind, net or "(no net)", round(a, 4), round(TO(p.x) - 20.0, 2), round(20.0 + PL.H - TO(p.y), 2)))
    return bad


def main(path):
    b = load_board(path)
    bad = check(b)
    regs = [r[0] for r in regions()]
    import canon
    out = dict(board=BOARD, approval_sha256=canon.approval_hash(path), regions=regs, ok=not bad,
               regions_sha256=canon.ve_regions_sha(PL),
               violations=[dict(region=r, kind=k, net=n, overlap_mm2=a, at=[x, y]) for r, k, n, a, x, y in bad])
    od = os.environ.get("VE_REGION_OUT") or os.path.join(PRJ, "gateB")      # list 12 item 27: route/ after routing
    os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "ve_region.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    if not regs:
        print("ve region: no VE_SIDE / BARRIER_STRIP on this board, nothing to check")
        return 1 if BC.get("VE_REGIONS_REQUIRED") else 0      # list 11 item 20: a board with regions always has them
    print(f"ve region: {'PASS' if not bad else f'FAIL, {len(bad)} item(s)'} ({', '.join(regs)}: no host copper in the VE "
          f"side, no copper in the strip)")
    for r, k, n, a, x, y in bad[:20]:
        print(f"  {r}: {k} {n} at ({x}, {y}), {a} mm^2")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, f"{BOARD}.kicad_pcb")))
