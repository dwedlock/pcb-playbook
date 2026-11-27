"""Routing stage (list 14): the converters' feedback and sense nets, and the small analog nets the gate B review listed
(GATE_B_REVIEW.md, "Routing-stage note"), routed by script before Freerouting so the autorouter cannot run them under a
switch node: placement.SENSE_NETS, each pair from a DRC of those nets alone (power_patch.drc_nets), shortest first,
through power_join's A* (its grid path straightened, list 13) at the net's class width (or placement.SENSE_WIDTH), L1
first and L6 by a via where L1 has no way, kept SW_KEEP mm further from every switch-node track and zone
(route_scripted.SW) than its clearance. Three rounds; what is still open is left to the autorouter and listed. Run with
KiCad's python (run_route.sh)."""
import os
import re
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import netnames as NN                                         # noqa: E402
import placement as PL                                        # noqa: E402
import power_join as PJ                                       # noqa: E402
import power_patch as PP                                      # noqa: E402
import zone_clear as ZC                                       # noqa: E402
from route_scripted import SW, side                            # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = os.path.join(PRJ, f"{BC.NAME}.kicad_pcb")
TO = pcbnew.ToMM
SW_KEEP = 0.3                 # mm beyond the pair clearance from switch-node copper
# switch nodes outside a SwitchNode class (cs_obd keeps them in Power): placement.SWITCH_NODES
SW = SW | {NN.bare(n) for n in getattr(PL, "SWITCH_NODES", ())}
PP.ESCAPE = False             # signal routing: the escape channels are for the power stage
PP.STRAIGHTEN = PJ.STRAIGHTEN = True     # (route_scripted, imported above, turns it off for its own nets)


def nets():
    only = {s for s in os.environ.get("SENSE_ONLY", "").split(",") if s}     # list 14: a subset first (cs_io 4 layers)
    return {NN.bare(n) for n in getattr(PL, "SENSE_NETS", ()) if not only or NN.bare(n) in only}


def drc():
    tmp = os.path.join(PRJ, "route", "_sense_drc.json")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    j = PP.drc_nets(PCB, nets(), tmp)
    os.remove(tmp)
    return j


def pairs(j):
    out = []
    for u in j.get("unconnected_items", []):
        its = u["items"]
        m = re.search(r"\[([^\]]*)\]", its[0]["description"])
        net = NN.bare(m.group(1)) if m else ""
        if net in nets() and len(its) == 2:
            out.append((net, [(i["pos"]["x"], i["pos"]["y"], i["description"]) for i in its]))
    return out


def sw_keep(b):
    """Switch-node tracks and zone fills, grown by SW_KEEP, as power_join EXTRA obstacles on their own layers (the
    clearance itself is added by power_join for the other net's real copper)."""
    out = []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) in SW:
            r = TO(t.GetWidth()) / 2 + SW_KEEP + PJ.W / 2
            out.append((t.GetLayer(), NN.bare(t.GetNetname()),
                        ("seg", TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), r)))
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) not in SW:
            continue
        for lay in z.GetLayerSet().CuStack():
            fp = z.GetFilledPolysList(lay)
            if not fp:
                continue
            g = pcbnew.SHAPE_POLY_SET(fp)
            g.Inflate(pcbnew.FromMM(SW_KEEP + PJ.W / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.01))
            for i in range(g.OutlineCount()):
                o = g.Outline(i)
                out.append((lay, NN.bare(z.GetNetname()),
                            ("poly", [(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())])))
    return out


def zone_keep(zones, net, half):
    """list 15 (route_finish): other nets' outer-layer power zones (zone_clear.power_zones: gate B's links and pours) as
    A* obstacles, grown by their clearance and half the track or via: a signal through a power link cut its fill
    (cs_core VSYS). The sense nets too: cs_cam's third route ran FB_1V35 through the L1 1V8_SG zone and zone_clear took
    it out again (2026-10-20)."""
    out = []
    for l, zn, z in zones:
        if zn == NN.bare(net):
            continue
        g = pcbnew.SHAPE_POLY_SET(z.Outline())
        g.Inflate(pcbnew.FromMM(ZC.CLR + half), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.01))
        for i in range(g.OutlineCount()):
            o = g.Outline(i)
            out.append((l, zn, ("poly", [(pcbnew.ToMM(o.CPoint(k).x), pcbnew.ToMM(o.CPoint(k).y)) for k in range(o.PointCount())])))
    return out


VE_KEEP = 0.62                # mm: cs_io's isolation clearance (0.6) + margin, round its VE side and barrier strip


def ve_keep(net):
    """cs_io (list 14): the VE side (host copper banned) and the barrier strip (all copper banned) as A* obstacles for
    `net`, grown by VE_KEEP and half the track, so a host line never plans a path through them (the exact check would
    reject it: route_sense's USBH lines did). Nothing on a board without them (cs_core)."""
    import ve_region_check as VR
    host = NN.bare(net) not in VR.VE_NETS
    out = []
    for _name, lay, ps, host_only in VR._regs():
        if host_only and not host:
            continue
        g = pcbnew.SHAPE_POLY_SET(ps)
        g.Inflate(pcbnew.FromMM(VE_KEEP + PJ.W / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.01))
        for i in range(g.OutlineCount()):
            o = g.Outline(i)
            out.append((lay, "", ("poly", [(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())])))
    return out


def main(rounds=3):
    b = load_board(PCB)
    NN.require(b, nets(), "sense net")
    prs = []
    for rnd in range(rounds):
        prs = pairs(drc())
        if not prs:
            break
        b = load_board(PCB)
        keep = PJ.rule_area_boxes(b)
        zones = ZC.power_zones(b)
        ok, failed = 0, []
        for net, (a, c) in sorted(prs, key=lambda pr: abs(pr[1][0][0] - pr[1][1][0]) + abs(pr[1][0][1] - pr[1][1][1])):
            # round 1 at the class width on a 0.05 mm grid; round 2 at 0.15 mm on a 0.025 mm grid with a via allowed;
            # round 3 at 0.12 mm (fine-pitch pins hemmed in by the converters' power copper), half a cell of margin
            # placement.SENSE_WIDTH: a net's own first-round width (cs_obd: the 50 ohm antenna feeds, 0.35 mm on L1
            # over the L2 GND of a JLC 7628 4-layer stack), else its class width
            w = (max(0.15, getattr(PL, "SENSE_WIDTH", {}).get(net) or PP.class_width(net)), 0.15, 0.12)[min(rnd, 2)]
            PJ.W, PJ.CLR = w, 0.15                    # (the class clearance + margin is added per net)
            PJ.EXTRA = sw_keep(b) + ve_keep(net) + zone_keep(zones, net, w / 2)
            la, lc = side(a[2]), side(c[2])
            PJ.LAYERS = tuple(PP.stack()["canon"][n] for n in os.environ.get("SENSE_LAYERS", "F.Cu,B.Cu").split(","))
            PJ.VIA_COST = 1e9 if rnd == 0 and la == lc else 30          # one layer first; a via from round 2
            PJ.STEP = 0.05 if rnd == 0 else 0.025
            PJ.GRID_MARGIN = 1.0 if rnd < 2 else 0.5
            PJ.VIA_D, PJ.VIA_DRILL = PP.signal_via(net, PP.vias.fit(0.45, 0.2))
            if PJ.join(b, net, a, c, keep):
                ok += 1
            else:
                failed.append(f"{net} {a[2][:30]} -> {c[2][:30]}")
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(PCB, b)
        print(f"sense round {rnd + 1}: {len(prs)} open pairs, joined {ok}, failed {len(failed)}")
    else:
        prs = pairs(drc())
    b = load_board(PCB)
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) in nets():
            t.SetLocked(True)
    save_board(PCB, b)
    for net, (a, c) in prs:
        print("   left to the autorouter:", f"{net} {a[2][:30]} -> {c[2][:30]}")


if __name__ == "__main__":
    main()
