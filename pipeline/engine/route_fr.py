"""Freerouting pass on a chosen set of nets and layers (playbook docs/08 section 6: one pass per net group, each locked
before the next). Exports the board to Specctra DSN and patches it:
  - only the chosen nets stay in the network (every other pad, track and via stays an obstacle);
  - the net classes are rebuilt from placement.NETCLASSES (KiCad's export of a board loaded without its project puts every
    net in one 0.2/0.2 mm class with 0.6 mm vias, which walls in every fine-pitch pin); supply rails on L1/L6 only;
  - layers outside the pass are switched off (layer_rule active off) and L3/L4 get their preferred directions;
  - the board's and the footprints' rule areas are injected from the board (keepouts(); the escape lanes too in a
    plane-net pass). A 2-layer board (cs_io: python run.py route_fr <pass>) routes on F.Cu and B.Cu (power_patch.stack).
Runs Freerouting headless, imports the session, refills, saves, and locks the copper.

    python route_fr.py <pass name>        (passes: see PASSES; PCB_FILE overrides the board)
Run with KiCad's python."""
import os
import shutil
import re
import subprocess
import sys
import time
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import placement as PL
import netnames as NN

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = os.environ.get("PCB_FILE", os.path.join(PRJ, f"{BC.NAME}.kicad_pcb"))
RT = os.path.join(os.path.dirname(PCB), "route") if "PCB_FILE" in os.environ else os.path.join(PRJ, "route")
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
# Java and the Freerouting jar are looked up when Freerouting runs, not at import (list 10 item 14: test_netnames
# imports every script, and run_gate_a.sh stopped there when FREEROUTING_JAR was unset)
# Freerouting's optimizer runs on its own thread pool (15 here) unless FR_THREADS is set, and then its result varies run
# to run (list 10: the same cs_io pass gave 205-247 items and the crystal 8.7-16.5 mm a line). With one optimizer thread
# (--router.optimizer.max_threads=1; Freerouting 2.5 ignores the old -mt) a pass repeats exactly, so cs_io's gate B sets
# FR_THREADS=1 and its approval hash is the same on every rerun. FR_TRIES reruns a pass that leaves its own nets open
BX0, BY0, H = 20.0, 20.0, PL.H

import power_patch as PP
ST = PP.stack()                             # placement.stack(), or a 2-layer board's roles (cs_io)
ROUTE = ST["route_layers"]                  # L1, L3, L4, L6, L8 on the 8-layer stack; F.Cu, B.Cu on 2 layers
ALL_SIGNALS = None        # every net except GND (planes + fan-out carry it)
# pass name -> (nets, routable layers, max passes)
PASSES = {
    "signals": (ALL_SIGNALS, ROUTE, 100),
    # capacity probe (trial copy only, never the design): every copper layer routable, as if 6 signal layers
    "capacity6": (ALL_SIGNALS, ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"), 3),
    "signals_probe": (ALL_SIGNALS, ROUTE, 3),
    # everything incl. GND and the rails: the router drops its own vias into the L2 GND plane and the L5 islands
    "all_probe": ("ALL", ROUTE, 3),
    "all": ("ALL", ROUTE, 60),
    # signals first: every net except the plane nets (GND, the 3V3_AO background, the L5 island rails); their pads get
    # plane vias afterwards in the space the signals leave (fanout2 + power_patch)
    # The cross class (the .kicad_dru's A-class-vs-the-rest clearance: cs_io's barrier, cs_probe's MeterHV 0.6 mm) is left
    # out and routed by the "barrier" pass after: in the pass its 0.6 mm became the DSN default clearance (0.63 mm) for
    # every pad, Freerouting saw 3197 violations, ran 30 min a pass and left 233 of 306 open (cs_probe, 2026-10-17)
    "signals_first": ("HOST", ROUTE, 35),           # every run so far plateaued by ~pass 30
    "signals_first_probe": ("HOST", ROUTE, 3),
    # then the plane nets on their own (signals locked): pad -> via -> plane, rails on L1/L6 where no island reaches
    "planes": ("PLANE", ROUTE, 6),
    # incremental: everything, starting from the signals-first result with the autorouted copper UNLOCKED (only the
    # scripted RF/crystal/switch-node copper and the VIPPO stay fixed) so the router can move signals for plane vias
    "all_incremental": ("ALL", ROUTE, 30),
    # gate B on a 2-layer board (cs_io, run_gate_b_io.sh; list 9 item 7): the supply rails only (power_patch.POWER minus
    # GND, plus placement.GATE_B_POWER_EXTRA, minus the cross class's nets, which the "barrier" pass routes), on both
    # layers; GND goes to the pours (power_fanout.py, gnd_pour.py)
    "power": ("POWER", ROUTE, 20),
    # the planes recipe (board.py PLANES_FR_RAILS, cs_cam on 6 layers): the supply rails that have no L5 island or fill
    # (the SG2002's small rails, the C6's, the sensor's), pad to pad, before the plane fan-out; the plane nets keep
    # their islands and joins (a router run on them would lay F/L6 copper beside the plane they already reach)
    "rails": ("RAILS", ROUTE, 20),
    # cs_io's VE.Direct side (list 9 dry run): every net of the .kicad_dru's cross class (Isolation: 0.6 mm to every
    # other net) in one pass, after the host side, so the pass's default clearance is the barrier's and its own pads keep
    # their 0.2 mm class clearance; the "power" pass leaves these nets out
    "barrier": ("CROSS", ROUTE, 20),
    # cs_io's UART crystal (list 9 item 15): Y1's XT1/XT2 lines cross U4 pins 6/7 (R5 sits on both straight lines), so
    # gate B routes them first, on both layers (the list 9 dry run: round R5 on B.Cu, no via; rev B: turn Y1 180
    # degrees). List 10: on B.Cu only the two lines close a loop round U4's supply cluster (C7/C8/C9/R5, U4.9), which
    # then has no way to 3V3_SENS; on both layers XT1 can hop (a via pair) and leave the cluster a way out. List 10:
    # its result varied run to run, so cs_io's gate B lays the best one as pre-links and no longer runs this pass
    "xtal": ({"UART_XT1", "UART_XT2"}, ROUTE, 10),
    # list 14, cs_io's routing stage: the host side's signals, every net but the plane nets (GND) and the cross class's
    # (the VE side, routed at gate B): with the VE side in the pass its 0.6 mm barrier became the DSN default clearance
    # (0.63 mm) and Freerouting saw 461 violations in the approved copy and left 35 connections open
    "host": ("HOST", ROUTE, 100),
}
DIRECTION = dict(ST["direction"])           # stack rule: L3 H, L4 V; L1/L6 any direction
import vias                                 # noqa: E402  the signal via (the owner 2026-10-17)
POWER_VIA = tuple(round(x * 1000) for x in vias.fit(0.45, 0.2))   # um: a rail in a signal class routes with the rails' via (0.2 mm drill, 0.125 ring)
SIG_VIA = tuple(round(x * 1000) for x in vias.signal_via())   # um: 350/200 (0.075 mm ring); vias.py
OWN_CLASS_VIAS = bool(BC.get("KEEP_CLASS_VIAS"))  # board.py: every class with a via of its own keeps it in Freerouting
# power classes keep their own via on every board (the owner 2026-10-17: only signal vias go to 0.35 / 0.2); board.py
# POWER_CLASSES names more (cs_ptz's Motor)
POWER_CLASSES = {"Power", "SwitchNode"} | set(BC.get("POWER_CLASSES", ()))
import density as _DN
# um: width, clearance (10 um margin included) for nets without a class: 127 / 140 against the house Default class's
# 0.13 mm clearance; a compact board's Default class is 0.10 / 0.10 mm (density.py), so its router gets 100 / 110
DEFAULT_RULE = (min(127, round(_DN.get("track") * 1000)), round(_DN.get("clearance") * 1000) + 10)
OUTER_ONLY = ("HighCurrent", "Power", "SwitchNode")             # supply rails never on L3/L4
# a board's own rail classes (cs_obd 6 layers: Rail, Rail3 for the narrower rails to fine-pitch pins)
OUTER_ONLY += tuple(getattr(PL, "OUTER_ONLY_EXTRA", ()))
# fast nets never on L8: it references L7, whose rail islands leave gaps (the owner 2026-10-11: "move fast lines off the
# L7 island gaps"); L1/L3 reference the L2 GND, L4/L6 the solid L5 3V3_AO plane
NOT_BOTTOM = tuple(getattr(PL, "NOT_BOTTOM", ("HighSpeed", "USB90")))   # a board may allow them (cs_obd: USB FS to
                                                                   # its ESD part and resistors on the bottom)
# placement.FAST_LAYERS (canonical names): the only layers those classes may use, the ones with a solid plane beside
# them (cs_probe 8 layers: L1 and L3 over the L2 GND; route 3 ran USB lines on L4 / L6 over L5's islands and on L7)
FAST_LAYERS = tuple(getattr(PL, "FAST_LAYERS", ()))
MIN_TRACK = 0.1             # mm: board minimum track width
DIR_COST = {"In2.Cu": 6.0, "In3.Cu": 6.0, "In5.Cu": 6.0}  # wrong-way cost (5: L6 19 % wrong way; 8: +35 unrouted)
MARGIN = 10                 # um added to every class clearance: Freerouting rounds ~5 um under KiCad's check
import power_stage as _PS
PLANE_NETS = {"GND"} | ({_PS.BACKGROUND} | set(_PS.ISLAND_NETS) if ST["power"] is not None else set())   # 2 layers: GND
GATE_B_POWER = ({NN.bare(n) for n in PP.POWER} | {NN.bare(n) for n in getattr(PL, "GATE_B_POWER_EXTRA", ())}) - {"GND"}


def K(x, y):
    return BX0 + x, BY0 + H - y


def net_class(bare):
    if bare.startswith("unconnected-"):
        return "NC"                  # single-pin nets: Default's rules, outside the barrier rule (the DRU's condition)
    return next((c for c, v in PL.NETCLASSES.items() if bare in v["nets"]), "kicad_default")


def class_um(cls):
    rr = PL.NETCLASSES.get(cls, {}).get("rules", {})
    return round(rr["clearance"] * 1000) if "clearance" in rr else DEFAULT_RULE[1] - MARGIN


def cross_rules():
    return PP.rules().get("cross", [])          # [(class, mm)]: the .kicad_dru's cross-class clearance rules


def pair_um(ca, cb):
    """The clearance KiCad's check asks between copper of classes ca and cb (um, no margin)."""
    v = max(class_um(ca), class_um(cb))
    for cls, cv in cross_rules():
        if (ca == cls) != (cb == cls) and "NC" not in (ca, cb):
            v = max(v, round(cv * 1000))
    return v


def vs_gap_um(bare):
    """A net's voltage spacing gap against any other net, outer layers (um; 0 at 15 V or less or with no
    board.NET_VOLTAGE): voltage_spacing.py's rule for it."""
    if not BC.get("NET_VOLTAGE") or os.environ.get("VSPACE_RULES", "1") == "0":
        return 0
    import voltage_spacing as VSP
    if VSP.net_volts(bare)[0] <= 15:
        return 0
    need = VSP.need()
    # Freerouting has one clearance per class pair for pads and tracks alike: the exposed-pad gap (A6), the larger
    return round(VSP.gaps(VSP.net_volts(bare)[0], need.margin + (1 if need.high(bare) else 0))["pad"] * 1000)


def keep_nets(txt, nets):
    """Which DSN nets this pass routes; the others are taken out of the DSN's network (Freerouting 2.5's batch router
    routes every net it is given: its -inc / ignore_net_classes setting is read by the GUI only), so their pins are
    netless to it, and it keeps only its default clearance to them: vias_and_rule() and keepouts() make that clearance
    right (list 9 dry run). Single-pin unconnected-* nets stay: there is nothing to route, and their pins keep a class.
    Returns (txt, counts, the classes routed, the classes taken out)."""
    net_re = re.compile(r'\n\s*\(net ("[^"]*"|\S+)\s*\n\s*\(pins[^)]*\)\s*\n\s*\)', re.S)
    cnt = {"kept": 0, "dropped": 0}
    kept, dropped = set(), set()
    cross = {c for c, _ in cross_rules()}

    def keep(m):
        n = NN.bare(m.group(1).strip('"'))
        cls = net_class(n)
        if cls == "NC":
            return m.group(0)
        if nets == "NOPLANE":
            ok = n not in PLANE_NETS
        elif nets == "PLANE":
            # pour-first GND (board.GND_POUR_FIRST): the pour and gate B's role vias carry GND, the router never wires it
            ok = n in PLANE_NETS and not (n == "GND" and BC.get("GND_POUR_FIRST", False))
        elif nets == "POWER":
            ok = n in GATE_B_POWER and cls not in cross
        elif nets == "RAILS":
            ok = n in GATE_B_POWER and n not in PLANE_NETS and cls not in cross
        elif nets == "CROSS":
            ok = cls in cross
        elif nets == "HOST":
            ok = n not in PLANE_NETS and cls not in cross
        else:
            ok = nets == "ALL" or (nets is None and n != "GND") or (nets not in (None, "ALL") and n in nets)
        if ok:
            cnt["kept"] += 1
            cnt.setdefault("nets", []).append(n)
            kept.add(cls)
            return m.group(0)
        cnt["dropped"] += 1
        dropped.add(cls)
        return ""
    return net_re.sub(keep, txt), cnt, kept, dropped


def keepouts(txt, names, layers, b, plane_pass=False, kept=frozenset(), dropped=frozenset(), gate_b_fill=False,
             kept_nets=(), body_keep=False):
    """Keep-outs written into the DSN structure (list 7 item 10.6/10.9), read from the board rather than placement
    constants: every rule area of the board and of every footprint (fp.Zones(): module antennas, u.FL, Tag-Connect; cs_io's
    U6 isolation gap) that forbids tracks and/or vias, as its own outline on its own layers (KiCad 10's export writes
    most of these too; a repeat is harmless). In a plane-net pass also the placement keep-out boxes (U16/U33 escape lanes,
    nRF match zone): plane vias and tracks stay out of them (power_fanout's fanout2 then reaches the plane pads allowed in
    a box). Signal passes leave the boxes to the router: the escaping pins' own tracks and vias need them."""
    ko = ""
    dsn = {b.GetLayerName(l): names[k] for k, l in ST["canon"].items() if k in names}

    def um(x, y):
        return f"{round(x * 1000)} {round(-y * 1000)}"
    zones = list(b.Zones()) + [z for fp in b.GetFootprints() for z in fp.Zones()]
    for z in zones:
        if not z.GetIsRuleArea() or not (z.GetDoNotAllowTracks() or z.GetDoNotAllowVias()):
            continue
        kind = "keepout" if z.GetDoNotAllowTracks() and z.GetDoNotAllowVias() else \
            "wire_keepout" if z.GetDoNotAllowTracks() else "via_keepout"
        o = z.Outline()
        for i in range(o.OutlineCount()):
            ln = o.Outline(i)
            pts = " ".join(um(pcbnew.ToMM(ln.CPoint(k).x), pcbnew.ToMM(ln.CPoint(k).y)) for k in range(ln.PointCount()))
            for l in z.GetLayerSet().CuStack():
                nm = dsn.get(b.GetLayerName(l))
                if nm:
                    ko += f'    ({kind} "ra" (polygon {nm} 0 {pts}))\n'
    # the approved power copper's zones (gate B's link zones and pours) on the routing layers, as filled: KiCad's DSN export
    # drops zones, so a signal pass routed straight through them; the refill then cut the pours' necks and zone_clear took
    # 242 signal items out again (cs_probe 2026-10-17: 105 links left open, 9 3V3 pins of U8/U11 cut off). In a signal
    # pass the fill (fractured: holes joined by slits) is a keepout and Freerouting keeps its own clearance to it.
    # Pours filled again after the pass (patch_dsn's repour: placement.ROUTE_REPOUR_NETS, pour-first GND) are no keep-out:
    # cs_probe's pour-first L1 / L6 GND fills (about 10,000 and 12,000 mm2 of a 13,600 mm2 board) came in here as
    # "power_zone" keep-outs and Freerouting left 688 of the signals open on every pass (2026-10-31)
    repour = {NN.bare(n) for n in getattr(PL, "ROUTE_REPOUR_NETS", ())} | \
        ({"GND"} if BC.get("GND_POUR_FIRST", False) else set())
    # The same fix came from cs_rad: the
    # pour-first GND fill covers both outer layers, and as a keepout it left Freerouting only L3 (cs_rad 2026-10-26:
    # 223 of 232 connections unrouted)
    n_fill = 0
    if not plane_pass:
        for z in b.Zones():
            if z.GetIsRuleArea() or not z.GetNetCode() or NN.bare(z.GetNetname()) in {NN.bare(n) for n in kept_nets} \
                    or NN.bare(z.GetNetname()) in repour:
                continue
            for l in z.GetLayerSet().CuStack():
                nm = dsn.get(b.GetLayerName(l))
                if not nm or pcbnew.LayerName(l) not in layers:
                    continue
                fp_ = z.GetFilledPolysList(l)
                for i in range(fp_.OutlineCount()):
                    ln = fp_.Outline(i)
                    if ln.PointCount() < 3:
                        continue
                    pts = " ".join(um(pcbnew.ToMM(ln.CPoint(k).x), pcbnew.ToMM(ln.CPoint(k).y)) for k in range(ln.PointCount()))
                    ko += f'    (keepout "power_zone" (polygon {nm} 0 {pts}))\n'
                    n_fill += 1
        print(f"  {n_fill} power zone fill(s) kept out of this pass", flush=True)
    # pads with no net and their own clearance (the fiducials' 0.6 mm): Freerouting keeps only its default clearance
    # to a netless pad (list 9 dry run: VBUS_IN 0.53 mm from cs_io's FID4), so the pad plus its clearance is a keepout
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetCode() > 0:
                continue
            clr = p.GetLocalClearance()
            clr = clr if isinstance(clr, int) else (clr.value() if clr is not None and hasattr(clr, "value") else 0)
            if not clr:
                continue
            c = p.GetPosition()
            for l in p.GetLayerSet().CuStack():
                nm = dsn.get(b.GetLayerName(l))
                if nm:
                    sz = p.GetSize(l)
                    dia = round(pcbnew.ToMM(max(sz.x, sz.y) + 2 * clr) * 1000)
                    ko += f'    (keepout "pad_clearance" (circle {nm} {dia} {um(pcbnew.ToMM(c.x), pcbnew.ToMM(c.y))}))\n'
    # list 11 item 14: no copper under a screw head (the mounting hole's Cmts.User circle) on the outer faces; GND is
    # never routed by Freerouting here (planes and pours), so the circle keeps every routed net out
    for ref, hx, hy, r in PP.screw_heads(b):
        for cname in ("F.Cu", "B.Cu"):
            nm = dsn.get(b.GetLayerName(PP.stack()["canon"][cname]))
            if nm:
                ko += f'    (keepout "screw_head" (circle {nm} {round(2 * r * 1000)} {um(hx, hy)}))\n'
    # a cross-class rule (cs_io's 'Isolation barrier', 0.6 mm from the VE side to every other net) when this pass routes
    # no net of that class: its pads, tracks and vias (netless to Freerouting here) plus the rule's clearance become
    # keepouts, so the pass's own nets keep the barrier without a 0.6 mm default clearance everywhere (list 9 dry run)
    for cls, cv in cross_rules():
        if cls in kept or cls not in dropped:
            continue
        gap = pcbnew.FromMM(cv) + MARGIN * 1000
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if net_class(NN.bare(p.GetNetname())) != cls:
                    continue
                for l in p.GetLayerSet().CuStack():
                    nm = dsn.get(b.GetLayerName(l))
                    if not nm:
                        continue
                    ps = pcbnew.SHAPE_POLY_SET()
                    p.TransformShapeToPolygon(ps, l, gap, pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
                    for i in range(ps.OutlineCount()):
                        ln = ps.Outline(i)
                        pts = " ".join(um(pcbnew.ToMM(ln.CPoint(k).x), pcbnew.ToMM(ln.CPoint(k).y))
                                       for k in range(ln.PointCount()))
                        ko += f'    (keepout "barrier" (polygon {nm} 0 {pts}))\n'
        for t in b.GetTracks():
            if net_class(NN.bare(t.GetNetname())) != cls:
                continue
            if t.GetClass() == "PCB_VIA":
                dia = round(pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu) + 2 * gap) * 1000)
                for nm in names.values():
                    ko += f'    (keepout "barrier" (circle {nm} {dia} {um(pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y))}))\n'
            else:
                nm = dsn.get(b.GetLayerName(t.GetLayer()))
                if nm:
                    w = round(pcbnew.ToMM(t.GetWidth() + 2 * gap) * 1000)
                    ko += (f'    (keepout "barrier" (path {nm} {w} {um(pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y))} '
                           f'{um(pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y))}))\n')
    # cs_io's VE side (placement.VE_SIDE, list 9 F): a host pass keeps out of it, every pass out of the barrier strip
    ve_side = getattr(PL, "VE_SIDE", None)
    if ve_side:
        lay_of = {"F": names.get("F.Cu"), "In1": names.get("In1.Cu"), "In2": names.get("In2.Cu"), "B": names.get("B.Cu")}   # list 14: cs_io inner layers
        for side, pts in ve_side.items():
            if lay_of[side] and not (kept & {c for c, _ in cross_rules()}):
                ko += f'    (keepout "ve_side" (polygon {lay_of[side]} 0 ' + " ".join(um(*K(x, y)) for x, y in pts) + "))\n"
        ve_pass = bool(kept & {c for c, _ in cross_rules()})
        for side, (x0, x1, y0, y1) in PL.BARRIER_STRIP.items():
            if ve_pass:            # Freerouting keeps the pass default (0.61 mm) from a keepout: C13.1 sits 0.29 mm off it
                x1 -= default_um(kept, dropped) / 1000
            if lay_of[side]:
                ko += (f'    (keepout "barrier_strip" (polygon {lay_of[side]} 0 ' +
                       " ".join(um(*K(x, y)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))) + "))\n")
    # a slotted or oval through-hole pad of a net this pass does not route (list 10: the USB-C shells' slots): KiCad's
    # DSN export gives Freerouting a smaller shape than the pad, so the cs_io crystal pass on B.Cu ran UART_XT1 inside
    # J3's shell clearance; the pad's real outline is a keepout (Freerouting keeps its pass default clearance from it,
    # now that KiCad's Default class is no longer named kicad_default in the DSN: classes(), list 11 item 22)
    routed = {NN.bare(m.group(1).strip('"')) for m in re.finditer(r'\n\s*\(net ("[^"]*"|\S+)\s*\n\s*\(pins', txt)}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if not p.HasHole() or NN.bare(p.GetNetname()) in routed:
                continue
            ds = p.GetDrillSize()
            if ds.x == ds.y and p.GetShape(pcbnew.F_Cu) == pcbnew.PAD_SHAPE_CIRCLE:
                continue
            for l in p.GetLayerSet().CuStack():
                nm = dsn.get(b.GetLayerName(l))
                if not nm:
                    continue
                ps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ps, l, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
                for i in range(ps.OutlineCount()):
                    o = ps.Outline(i)
                    pts = " ".join(um(pcbnew.ToMM(o.CPoint(k).x), pcbnew.ToMM(o.CPoint(k).y)) for k in range(o.PointCount()))
                    ko += f'    (keepout "slot_pad" (polygon {nm} 0 {pts}))\n'
    # list 14: routing-stage keep-outs (placement.ROUTE_KEEPOUTS, board frame (x0, y0, x1, y1, side 'F'/'B'/'both',
    # tag)), in every pass: copper the gate B review fixed (cs_io's Y1 crystal and its lines) keeps every routed net out
    # of its area. They are not KEEPOUT_BOXES (those bind placement and are in the approved gate records)
    for x0, y0, x1, y1, side, tag in getattr(PL, "ROUTE_KEEPOUTS", []):
        (kx0, ky1), (kx1, ky0) = K(x0, y0), K(x1, y1)
        rect = f"{round(kx0 * 1000)} {round(-ky1 * 1000)} {round(kx1 * 1000)} {round(-ky0 * 1000)}"
        for lay in ([{"F": "F.Cu", "B": "B.Cu"}[side]] if side in ("F", "B") else list(names)):
            if lay in names:
                ko += f'    (keepout "{tag}" (rect {names[lay]} {rect}))\n'
    # gate B's outer-layer power zones (pours and link zones) of a net this pass does not route: the DSN keeps no copper
    # of a net taken out of the network, so Freerouting routed straight through them and zone_clear took that copper
    # out again (cs_obd on 6 layers: 106 items in the L1/L6 5V pours, 107 links left open). The zone's gate B fill (not
    # its outline, which on cs_obd took in whole fields of signal pads) is a keepout on its own layer, so the router goes
    # round the approved copper as zone_clear requires. KiCad stores a fill fractured (no holes), so a pad in a hole of
    # the fill stays reachable by a via in that hole. Grounds are refilled instead.
    # list 16: in the routing stage the fill is the frozen gate B copy's (zone_clear's reference), not this board's: the
    # stage's refills here run without the project's rules (0.2 mm, not the Bus class's 0.25), so cs_obd's U16 5V pour
    # flooded its whole 9 x 12 mm outline over U16's, R77's and D22's CAN3 pads, and those links stayed open
    gb = os.path.join(PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    zb = load_board(gb) if gate_b_fill and os.path.exists(gb) else b
    grounds = {"GND"} | set(BC.get("GROUND_NETS", ())) | {NN.bare(n) for n in getattr(PL, "ROUTE_REPOUR_NETS", ())}
    for z in zb.Zones():
        n = NN.bare(z.GetNetname())
        if z.GetIsRuleArea() or not n or n in grounds or n in routed:
            continue
        for l in z.GetLayerSet().CuStack():
            nm = dsn.get(b.GetLayerName(l))
            if not nm or l not in (pcbnew.F_Cu, pcbnew.B_Cu):
                continue
            o = z.GetFilledPolysList(l)
            for i in range(o.OutlineCount()):
                ln = o.Outline(i)
                pts = " ".join(um(pcbnew.ToMM(ln.CPoint(k).x), pcbnew.ToMM(ln.CPoint(k).y)) for k in range(ln.PointCount()))
                ko += f'    (keepout "power_zone" (polygon {nm} 0 {pts}))\n'
    # the strips of gate B's inner power islands (PP.island_strips: the parts narrower than board.ISLAND_STRIP_MM) of a
    # net this pass does not route are via keep-outs: Freerouting drops vias through a plane of another net, and on
    # cs_cam's second route four of them cut the 1.4 mm 0V9_SG strip on L5 (power gate open). An island's body stays
    # open to vias (perforated, not cut)
    for n, ps in PP.island_strips(b):
        if n in routed:
            continue
        for i in range(ps.OutlineCount()):
            ln = ps.Outline(i)
            pts = " ".join(um(pcbnew.ToMM(ln.CPoint(k).x), pcbnew.ToMM(ln.CPoint(k).y)) for k in range(ln.PointCount()))
            for kname in layers:
                if kname in names:
                    ko += f'    (via_keepout "island_strip" (polygon {names[kname]} 0 {pts}))\n'
    # FR_ESCAPES=1 (a routed gate B's power pass, cs_cam): every IC signal pin's escape strip (escapes.py, what the
    # gate B tools already keep clear) is a keepout on its layer. Without it Freerouting ran the SG2002 rails along the
    # 0.35 mm pitch rows, walling in the signal pins and the supply pins alike; power_join's fine-pitch lead-ins
    # (JOIN_FINE_PITCH) then reach the supply pins between the strips
    if os.environ.get("FR_ESCAPES") == "1":
        import escapes
        for x0, y0, x1, y1, _net, lay in escapes.escape_boxes(b):
            nm = names.get("F.Cu" if pcbnew.F_Cu in lay else "B.Cu")
            if nm:
                ko += (f'    (keepout "escape" (rect {nm} {round(x0 * 1000)} {round(-y1 * 1000)} {round(x1 * 1000)} '
                       f'{round(-y0 * 1000)}))\n')
    # FR_BOXES=1 (a routed gate B's power pass, cs_cam): the placement keep-out boxes are keep-outs for the rails too,
    # except a box with a supply pad of one of its allowed parts inside it (a pin's spur and its cap: the rail reaches
    # them there). Without it the power pass ran 1V8 up the SG2002's camera lanes, which only the signal pass may use
    lanes = os.environ.get("FR_BOXES") == "1" and not plane_pass
    if lanes:
        from design import ROLE
        fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    # In a signal pass a box with no allowed parts (cs_rad's detector-cap wall ring: no copper on L1 under the gasket)
    # is a keepout too, as keepout_check holds it after; a box that allows parts stays open (their nets route into it),
    # and so does every box on a board whose boxes are signal lanes (KEEPOUT_BOXES_SIGNALS, cs_cam)
    sig_boxes = [] if plane_pass or lanes or BC.get("KEEPOUT_BOXES_SIGNALS") else getattr(PL, "KEEPOUT_BOXES", [])
    for x0, y0, x1, y1, side, tag, *allowed in sig_boxes:
        if allowed and allowed[0]:
            # placement.VIA_KEEPOUT_BOXES (tags): an allowed box still keeps every via out; its parts' nets reach
            # their pads on the box's side and drop outside it (cs_rad 2026-11-03: an LED net's via 0.006 mm into
            # the GNSS module's box in every trial)
            if tag in getattr(PL, "VIA_KEEPOUT_BOXES", ()):
                (kx0, ky1), (kx1, ky0) = K(x0, y0), K(x1, y1)
                rect = f"{round(kx0 * 1000)} {round(-ky1 * 1000)} {round(kx1 * 1000)} {round(-ky0 * 1000)}"
                ko += f'    (via_keepout "box" (rect {names["F.Cu"]} {rect}))\n'
            continue
        (kx0, ky1), (kx1, ky0) = K(x0, y0), K(x1, y1)
        rect = f"{round(kx0 * 1000)} {round(-ky1 * 1000)} {round(kx1 * 1000)} {round(-ky0 * 1000)}"
        if side == "B":
            ko += f'    (wire_keepout "box" (rect {names["B.Cu"]} {rect}))\n'
            continue
        for lay in (["F.Cu"] if side == "F" else list(names)):
            ko += f'    (keepout "box" (rect {names[lay]} {rect}))\n'
    if plane_pass or lanes:
        for x0, y0, x1, y1, side, tag, *allowed in getattr(PL, "KEEPOUT_BOXES", []):
            (kx0, ky1), (kx1, ky0) = K(x0, y0), K(x1, y1)
            if lanes and allowed and any(
                    kx0 < pcbnew.ToMM(p.GetPosition().x) < kx1 and ky0 < pcbnew.ToMM(p.GetPosition().y) < ky1
                    for r in allowed[0] if ROLE.get(r) in fps for p in fps[ROLE[r]].Pads()
                    if NN.bare(p.GetNetname()) in GATE_B_POWER):
                continue
            rect = f"{round(kx0 * 1000)} {round(-ky1 * 1000)} {round(kx1 * 1000)} {round(-ky0 * 1000)}"
            if side == "B":           # a bottom-part keep-out: bottom tracks only
                ko += f'    (wire_keepout "box" (rect {names["B.Cu"]} {rect}))\n'
                continue
            for lay in (["F.Cu"] if side == "F" else list(names)):
                ko += f'    (keepout "box" (rect {names[lay]} {rect}))\n'
    # board.NO_UNDER_BODY (the owner 2026-11-04: "please dont route underbody where possible"): every IC's core, the body
    # inside its edge pads (bodies.py), is a keepout on its side in the signal passes (body_keep; not the plane, rail,
    # power or barrier passes: gate B's own power copper and the exposed pads' GND)
    if body_keep:
        import bodies
        if bodies.enabled():
            ko += bodies.dsn_keepouts(b, names)
    i = txt.index('\n    (via "') + 1
    return txt[:i] + ko + txt[i:]


def vias_and_rule(txt, names, kept=frozenset(), dropped=frozenset()):
    span = re.search(r'\(padstack "Via\[(0-\d+)\]_', txt).group(1)     # Via[0-5] on 6 layers, Via[0-7] on 8
    vname = f"Via[{span}]_{SIG_VIA[0]}:{SIG_VIA[1]}_um"
    sizes = {SIG_VIA, POWER_VIA} | {class_via(c) for c in PL.NETCLASSES if c != "HighCurrent"}
    for d, h in sorted(sizes):              # the signal via, the rails' via + every class via (FinePitch; with SIGNAL_VIA, Power too)
        vn = f"Via[{span}]_{d}:{h}_um"
        if vn in txt:
            continue
        ps = f'    (padstack "{vn}"\n' + "".join(f"      (shape (circle {nm} {d}))\n" for nm in names.values())
        ps += "      (attach off)\n    )\n"
        i = txt.index('    (padstack "Via[')
        txt = txt[:i] + ps + txt[i:]
        i = txt.index('\n    (via "') + len('\n    (via ')
        txt = txt[:i] + f'"{vn}" ' + txt[i:]
    # structure-level default rule
    i = txt.index("\n    (rule\n", txt.index('\n    (via "'))
    j = txt.index("\n    )", i)
    rule = txt[i:j]
    rule = re.sub(r"\(width \d+\)", f"(width {DEFAULT_RULE[0]})", rule, count=1)
    # what Freerouting keeps from netless pins (netless pads, and every pad of a net this pass leaves out): the largest
    # clearance KiCad's check asks between a class routed here and a class left out (or a netless pad, Default), so the
    # 0.2 mm Power/GND pads keep 0.2 mm (list 9 dry run: 0.155 mm). A cross-class rule against a class left out is
    # keepouts instead (keepouts()); against the class routed here it is this clearance (the barrier pass: 0.6 mm).
    rule = re.sub(r"\(clearance \d+\)", f"(clearance {default_um(kept, dropped)})", rule, count=1)
    return txt[:i] + rule + txt[j:], vname


POLY_MARGIN = int(os.environ.get("FR_POLY_MARGIN", 20))   # um more on the default clearance: KiCad's DSN export draws oval and round pads as polygons
                           # inside the true outline (XT1 came 0.18 mm from J3's oval shell tab, 0.2 asked; list 9 F)


def default_um(kept, dropped):
    """The pass's DSN default clearance (um, margin included): see vias_and_rule()."""
    cross = {c for c, _ in cross_rules()}
    worst = DEFAULT_RULE[1]
    for ka in kept or {"kicad_default"}:
        for kb in set(dropped) | {"kicad_default"}:
            if kb in cross and ka not in cross:
                continue                                # keepouts round those items
            worst = max(worst, pair_um(ka, kb) + MARGIN)
    return worst + POLY_MARGIN


def edge_um():
    """The .kicad_dru's copper-to-edge rule (um), 0 if it has none."""
    dru = os.path.join(PP.PRJ, f"{PP.BOARD}.kicad_dru")
    m = re.search(r"\(constraint edge_clearance \(min ([\d.]+)mm\)\)", open(dru, encoding="utf-8").read())         if os.path.exists(dru) else None
    return round(float(m.group(1)) * 1000) if m else 0


FR_EDGE_KEEP_UM = 0        # what Freerouting 2.5 is counted on to keep from the DSN boundary (um): cs_obd gate B
                           # measured 0.115 mm (3V3 0.3 mm tracks 0.365 mm from a 0.1 mm-inset boundary), less than
                           # the pass's default clearance (0.28) and the routed class's (0.21) that the inset assumed;
                           # its 6-layer routing then put a via 0.035 mm and a track 0.08 mm from the 0.21 mm-inset
                           # boundary (0.245 / 0.29 mm from the edge), so the inset is now the whole rule + margin


def inset_boundary(txt, by_um):
    """The DSN's board boundary moved in by by_um: Freerouting keeps only about FR_EDGE_KEEP_UM from the boundary
    (list 9 F: a VBUS_IN track 0.21 mm from cs_io's corner arc, under JLC's 0.3 mm copper-to-edge rule)."""
    if by_um <= 0:
        return txt
    m = re.search(r"\(boundary\s*\(path pcb 0\s+([-\d.\s]+)\)", txt)
    if not m:
        return txt
    nums = [float(v) for v in m.group(1).split()]
    ps = pcbnew.SHAPE_POLY_SET(); ps.NewOutline()
    for x, y in zip(nums[0::2], nums[1::2]):
        ps.Append(int(round(x * 10)), int(round(y * 10)))
    ps.Inflate(-int(by_um * 10), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 20)
    ln = ps.Outline(0)
    pts = [(ln.CPoint(k).x / 10, ln.CPoint(k).y / 10) for k in range(ln.PointCount())]
    pts.append(pts[0])
    body = "  ".join(f"{x:g} {y:g}" for x, y in pts)
    return txt[:m.start(1)] + body + txt[m.end(1):]


def grow_cutouts(txt, by_um):
    """KiCad writes an internal Edge.Cuts cutout (NAV54L's U-slot round the BME688 island) as an all-layer keepout
    `(keepout "" (polygon signal 0 ...))`, which Freerouting keeps only its default clearance from: NAV54L's gate B put
    two +3V3 tracks under JLC's 0.3 mm copper-to-edge rule at the slot's tip (2026-10-26). Each one grows by by_um, as
    inset_boundary moves the outer boundary in."""
    if by_um <= 0:
        return txt

    def grow(m):
        nums = [float(v) for v in m.group(2).split()]
        ps = pcbnew.SHAPE_POLY_SET(); ps.NewOutline()
        for x, y in zip(nums[0::2], nums[1::2]):
            ps.Append(int(round(x * 10)), int(round(y * 10)))
        ps.Inflate(int(by_um * 10), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 20)
        ln = ps.Outline(0)
        pts = [(ln.CPoint(k).x / 10, ln.CPoint(k).y / 10) for k in range(ln.PointCount())]
        pts.append(pts[0])
        return m.group(1) + "  ".join(f"{x:g} {y:g}" for x, y in pts) + m.group(3)
    return re.sub(r'(\(keepout "" \(polygon signal 0\s+)([-\d.\s]+)(\)\))', grow, txt)


def class_via(cls):
    """(diameter, drill) um of the via Freerouting gives a class: 0.6/0.3 for HighCurrent, a class's own via when it is
    a power class (POWER_CLASSES: power vias keep their size), smaller than the signal via (FinePitch) or the board sets
    KEEP_CLASS_VIAS, else the signal via (a signal class's larger via, cs_core's 0.45 FinePitch, gives way to it)."""
    if cls == "HighCurrent":
        return (600, 300)
    rr = PL.NETCLASSES.get(cls, {}).get("rules", {})
    if "via_diameter" in rr and (cls in POWER_CLASSES or OWN_CLASS_VIAS or round(rr["via_diameter"] * 1000) < SIG_VIA[0]):
        return (round(rr["via_diameter"] * 1000), round(rr["via_drill"] * 1000))
    if cls in POWER_CLASSES:
        return POWER_VIA                        # a power class with no via of its own (cs_probe's SwitchNode)
    return SIG_VIA


def v2v_rule():
    """Hole to hole between two vias, mm: the .kicad_dru's "JLC via to via hole" rule, else its one hole-to-hole rule."""
    r = PP.rules()
    return r.get("via_to_via", r["hole_to_hole"])


def hole_rule(a_is_via, b_is_via):
    """The hole-to-hole rule (mm) for one pair of drills: via to via, or anything with a pad hole."""
    return v2v_rule() if a_is_via and b_is_via else PP.rules()["hole_to_hole"]


def via_spacing(txt, kept=None):
    """List 9 item 12: JLC's hole-to-hole rule for Freerouting's vias, as a via-to-via copper clearance: centres at least
    hole to hole + drill apart, so copper edge to edge = hole_to_hole + drill - diameter (0.5 + 0.2 - 0.35 = 0.35 mm for
    the signal via) + MARGIN; post_check() still fails the run on any new via that breaks it. Only the vias of the
    classes this pass routes count (`kept`): cs_ptz's power pass keeps its 0.26 mm for the 0.45/0.2 class vias while
    the signal pass asks 0.35 mm."""
    gap = via_gap(kept)
    key = "      (clearance 50 (type smd_smd))\n"
    i = txt.index(key) + len(key)
    return txt[:i] + f"      (clearance {gap} (type via_via))\n" + via_copper(txt, kept, "      ") + txt[i:]


def via_copper_gap(kept=None):
    """The copper clearance (um, margin included) a via needs from other nets' tracks and pads so its HOLE keeps the
    board's hole-to-copper rule: hole clearance less the via's ring. The house via (0.35 / 0.2 mm, ring 0.075) needs
    0.125 mm, which every class clearance covers. A compact board's 0.25 / 0.15 mm via has a 0.05 mm ring, so it needs
    0.15 mm where its tracks need only 0.10: without this the router set vias 0.10 mm from tracks and KiCad's check
    failed each one (the nRF54L15 compact fixture, 2026-12-10: 32 hole clearance errors in one pass)."""
    sizes = ({class_via(c) for c in kept} if kept else set()) | {SIG_VIA}
    return max(round(vias.HOLE_CLEARANCE * 1000) - (d - h) // 2 for d, h in sizes) + MARGIN   # the via figure: the
    # rules file's 0.3 mm is for through-hole pads, and power_patch.rules() reports the larger of the two


def via_copper(txt, kept, indent):
    """The via-to-track / pad clearance lines for a DSN rule, or '' where the rule's own clearance already covers
    via_copper_gap() (every board with the house via: its DSN is unchanged)."""
    if _DN.name() == "legacy":
        return ""                                      # boards begun before the profiles keep their rule file as it was
    need = via_copper_gap(kept)
    m = re.search(r"\(rule\n\s+\(width \d+\)\n\s+\(clearance (\d+)\)", txt)
    if m and int(m.group(1)) >= need:
        return ""
    return "".join(f"{indent}(clearance {need} (type {t}))\n" for t in ("wire_via", "smd_via", "pin_via"))


def via_gap(kept=None):
    """The via-to-via copper clearance (um) via_spacing asks for: from the board's via-to-via hole rule (the general
    hole-to-hole rule on a board with one rule for every hole; density.py)."""
    h2h = v2v_rule()
    if kept:
        sizes = {class_via(c) for c in kept} | {POWER_VIA}
    else:
        sizes = {SIG_VIA, POWER_VIA} | {(round(c["rules"]["via_diameter"] * 1000), round(c["rules"]["via_drill"] * 1000))
                             for c in PL.NETCLASSES.values() if "via_diameter" in c["rules"]}
    return max(round(h2h * 1000) + h - d for d, h in sizes) + MARGIN


def class_via_spacing(txt, kept=None):
    """The via-to-via clearance in every class and class_class rule too: a net class's own rule stands in for the
    structure's, and with the structure line alone cs_cam's first route (2026-10-20) still had 58 new Dflt / FinePitch
    vias under the 0.5 mm hole-to-hole rule (post_check took them out, with the 77 tracks ending on them)."""
    gap = via_gap(kept)
    extra = via_copper(txt, kept, "        ")
    return re.sub(r"(\n        \(clearance \d+\)\n)(      \)\n    \))",
                  lambda m: m.group(1) + f"        (clearance {gap} (type via_via))\n" + extra + m.group(2), txt)


def post_check(b, before):
    """List 9 item 12: every via Freerouting added keeps the board's hole-to-hole rule to every other drill (vias and pad
    holes). Returns the breaches (empty: clean)."""
    h2h = PP.rules()["hole_to_hole"] - 1e-3
    holes = [(t.GetPosition(), t.GetDrillValue(), t) for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    holes += [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y), p) for fp in b.GetFootprints()
              for p in fp.Pads() if p.GetDrillSize().x > 0]
    bad = []
    for pos, dr, t in holes:
        if t.GetClass() != "PCB_VIA" or (t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y,
                                          t.GetNetname()) in before:
            continue
        for pos2, dr2, t2 in holes:
            if t2 is t:
                continue
            gap = pcbnew.ToMM(int(((pos.x - pos2.x) ** 2 + (pos.y - pos2.y) ** 2) ** 0.5)) - pcbnew.ToMM(dr + dr2) / 2
            if gap < hole_rule(True, t2.GetClass() == "PCB_VIA") - 1e-3:
                bad.append(f"via at ({pcbnew.ToMM(pos.x):.2f}, {pcbnew.ToMM(pos.y):.2f}) {gap:.3f} mm hole to hole")
                break
    return bad


def layer_rules(txt, names, layers):
    rules = []
    for kname, nm in names.items():
        if kname not in layers:
            rules.append(f"      (layer_rule {nm} (active off))")
        else:
            d = DIRECTION.get(kname, "horizontal")
            against = 3.0 if kname in DIRECTION else 1.0
            rules.append(f"      (layer_rule {nm} (active on) (preferred_direction {d}) (preferred_direction_trace_costs 1.0)"
                         f" (against_preferred_direction_trace_costs {against}))")
    block = "      (autoroute_settings\n" + "\n".join("  " + r for r in rules) + "\n      )\n"
    # inside the structure's (rule ...): placed at the end of (structure ...), Freerouting 2.5 stops reading the parts
    key = "      (clearance 50 (type smd_smd))\n"
    i = txt.index(key) + len(key)
    return txt[:i] + block + txt[i:]


DSN_DEFAULT = "Dflt"


def dsn_class(cls):
    """The class's name in the DSN (KiCad's Default class must not be called kicad_default there: classes())."""
    return DSN_DEFAULT if cls == "kicad_default" else cls


def classes(txt, names, vname, layers):
    """The DSN's classes rebuilt from placement.NETCLASSES (single-pin unconnected-* nets in NC, Default's rules). Every
    pair of classes gets an explicit class_class clearance, as KiCad's check asks it (pair_um: the larger of the two,
    or a .kicad_dru cross-class rule) + MARGIN (list 9). KiCad's Default class is written as DSN_DEFAULT ("Dflt"), not
    kicad_default: Freerouting 2.5 maps a class named kicad_default onto its own default class, clearance class 1, and
    sets that to 140 um (Network.java addClearanceRule), which overrode the pass's default clearance (vias_and_rule) for
    every netless pin and every pad of a net the pass leaves out (list 11 item 22; list 10 item 13 had not done it)."""
    a = txt.index("    (class kicad_default")
    b_ = txt.index("\n  )\n  (wiring")
    head = txt[a + len("    (class kicad_default"):txt.index("(circuit", a)]
    members = re.findall(r'"[^"]+"|[^\s()]+', head)
    # a supply rail by check_layer_rules' name test in a class that may use L3/L4 (1V1, CC_VDD, RP_ADC_AVDD in Default)
    # goes in a DSN class of its own with the same rules, on L1/L6 only (cs_probe 2026-10-17: 9 layer-rule violations)
    import check_layer_rules as CLR
    rail = CLR.supply_matcher(None, use_classes=False)
    by_class, is_rail, base, vs_um = {}, set(), {}, {}
    for n in members:
        cls = net_class(NN.bare(n.strip('"')))
        key = cls
        if cls not in OUTER_ONLY and cls != "NC" and rail(n.strip('"')):
            key = f"{cls}__rail"
            is_rail.add(key)
        g = vs_gap_um(NN.bare(n.strip('"'))) if cls != "NC" else 0
        if g:
            # voltage spacing (voltage_spacing.py): a net above 15 V goes in a DSN class of its own gap, so new
            # signal copper keeps that gap from it (its pair rule below)
            key2 = f"{key}__vs{g}"
            if key in is_rail:
                is_rail.add(key2)
            key = key2
        base[key], vs_um[key] = cls, g
        by_class.setdefault(key, []).append(n)
    out = []
    for key, mem in by_class.items():
        cls = base[key]
        rr = PL.NETCLASSES.get(cls, {}).get("rules", {})
        w = round(rr["track_width"] * 1000) if "track_width" in rr else DEFAULT_RULE[0]
        c = round(rr["clearance"] * 1000) + MARGIN if "clearance" in rr else DEFAULT_RULE[1]
        c = max(c, vs_um[key] + MARGIN if vs_um[key] else 0)
        via = vname.split("_")[0] + "_{}:{}_um".format(*class_via(cls))
        if key in is_rail and cls not in POWER_CLASSES and cls != "HighCurrent":
            via = vname.split("_")[0] + f"_{POWER_VIA[0]}:{POWER_VIA[1]}_um"       # a rail in a signal class: power via
        circuit = f'        (use_via "{via}")\n'
        # Freerouting routes on 'power'-type layers too: every class names its layers (supply rails L1/L6 only)
        outer = cls in OUTER_ONLY or key in is_rail
        use = [l for l in layers if (not outer or l in ("F.Cu", "B.Cu")) and not (cls in NOT_BOTTOM and l == "B.Cu")
               and not (cls in NOT_BOTTOM and FAST_LAYERS and l not in FAST_LAYERS)] or list(layers)
        circuit += "        (use_layer " + " ".join(names[l] for l in use) + ")\n"
        dname = dsn_class(cls) + ("_rail" if key in is_rail else "") + (f"_vs{vs_um[key]}" if vs_um[key] else "")
        out.append(f"    (class {dname} " + " ".join(mem) + f"\n      (circuit\n{circuit}      )\n"
                   f"      (rule\n        (width {w})\n        (clearance {c})\n      )\n    )")
    # list 9 item 9: the .kicad_dru's cross-class rules too (gate B's DRC checks them as well)
    cc = []
    ks = list(by_class)
    dn = {k: dsn_class(base[k]) + ("_rail" if k in is_rail else "") + (f"_vs{vs_um[k]}" if vs_um[k] else "") for k in ks}
    for i, ka in enumerate(ks):
        for kb in ks[i + 1:]:
            ca, cb = base[ka], base[kb]
            v = max(pair_um(ca, cb), vs_um[ka], vs_um[kb])
            cc.append(f"    (class_class (classes {dn[ka]} {dn[kb]})\n      (rule\n        (clearance {v + MARGIN})\n"
                      f"      )\n    )")
    return txt[:a] + "\n".join(out + cc) + txt[b_:], {k: len(v) for k, v in by_class.items()}


def _items(lines):
    """Split a section's body lines into its top-level items (a line at 4 spaces' indent opening one, plus the lines
    until its parentheses close)."""
    out, cur, depth = [], [], 0
    for ln in lines:
        if depth == 0 and cur:
            out.append(cur); cur = []
        cur.append(ln)
        depth += ln.count("(") - ln.count(")")
    if cur:
        out.append(cur)
    return out


_WIRE = re.compile(r"^(\s*)\(wire \(path (\S+) (\S+)((?:\s+-?[\d.]+\s+-?[\d.]+)+)\)(.*)$")


def _split_wire(item):
    """A fixed wire of several points as one 2-point wire per segment, each written from its lower end: KiCad's DSN
    export joins touching segments into one path in board order, so the same copper came out as different paths."""
    if len(item) != 1:
        return [item]
    m = _WIRE.match(item[0])
    if not m:
        return [item]
    ind, lay, w, pts, tail = m.groups()
    v = pts.split()
    xy = [(v[k], v[k + 1]) for k in range(0, len(v), 2)]
    out = []
    for a, c in zip(xy, xy[1:]):
        a, c = sorted((a, c), key=lambda q: (float(q[0]), float(q[1])))
        out.append([f"{ind}(wire (path {lay} {w}  {a[0]} {a[1]}  {c[0]} {c[1]}){tail}"])
    return out or [item]


def canonical_order(txt):
    """The DSN's keepouts and fixed wiring in a fixed form and order (list 10). KiCad writes a board's items in UUID
    order, and every gate B run gives its new copper new UUIDs, so the same copper reached Freerouting in a different
    order (and joined into different paths) on each run, and even with one optimizer thread the result followed it
    (cs_io: one run complete, the next four power opens). Split into single segments and sorted by their text, a pass
    sees the same input whenever the copper is the same."""
    ls = txt.split("\n")
    try:
        s0 = next(i for i, ln in enumerate(ls) if ln.startswith("  (structure"))
        s1 = next(i for i in range(s0 + 1, len(ls)) if ls[i] == "  )")
        w0 = next(i for i, ln in enumerate(ls) if ln.startswith("  (wiring"))
        w1 = next(i for i in range(w0 + 1, len(ls)) if ls[i] == "  )")
    except StopIteration:
        return txt
    items = _items(ls[s0 + 1:s1])
    ko = [it for it in items if re.match(r"    \((\w+_)?keepout\b", it[0])]
    if ko:
        first = next(k for k, it in enumerate(items) if it is ko[0])
        rest = [it for it in items if not any(it is k for k in ko)]
        items = rest[:first] + sorted(ko, key=lambda it: "\n".join(it)) + rest[first:]
    body = [ln for it in items for ln in it]
    wires = sorted({"\n".join(s): s for it in _items(ls[w0 + 1:w1]) for s in _split_wire(it)}.values(),
                   key=lambda it: "\n".join(it))
    ls = ls[:s0 + 1] + body + ls[s1:w0 + 1] + [ln for it in wires for ln in it] + ls[w1:]
    return "\n".join(ls)


def patch_dsn(path, names, nets, layers, b):
    txt = open(path).read()
    for kname, nm in names.items():
        if kname not in layers:
            txt = re.sub(r"(\(layer " + re.escape(nm) + r"\s+\(type )signal", r"\1power", txt)
    txt, cnt, kept, dropped = keep_nets(txt, nets)
    # list 14: pours that are filled again after the pass (placement.ROUTE_REPOUR_NETS: cs_io's GND and VE_GND on both
    # layers) are left out of the DSN, or Freerouting takes their outlines for copper and has no room; the refill after
    # the import flows them round the new tracks. Never cs_core's L1 power zones (approved copper with fixed outlines)
    # pour-first GND (board.GND_POUR_FIRST) is one of them: gate B draws the L1 / L6 GND pours over the whole board and
    # the router never wires GND, so with their outlines in the DSN Freerouting had L3 / L4 alone (cs_cam's first route,
    # 2026-10-20: 46 connections unrouted, 33 % wrong way); gnd_pour refills them round the new tracks
    repour = ({NN.bare(n) for n in getattr(PL, "ROUTE_REPOUR_NETS", ())} |
              ({"GND"} if BC.get("GND_POUR_FIRST", False) else set())) - set(cnt.get("nets", []))
    if repour:
        txt = re.sub(r'\n\s*\(plane ("[^"]*"|\S+) \(polygon [^()]*\)(?:\s*\(window \(polygon [^()]*\)\))*\s*\)',
                     lambda m: "" if NN.bare(m.group(1).strip('"')) in repour else m.group(0), txt)
    txt = keepouts(txt, names, layers, b, nets == "PLANE", kept, dropped, gate_b_fill=nets not in ("POWER", "CROSS"),
                   kept_nets=cnt.get("nets", []), body_keep=nets not in ("PLANE", "POWER", "RAILS", "CROSS"))
    txt, vname = vias_and_rule(txt, names, kept, dropped)
    txt = layer_rules(txt, names, layers)
    txt = via_spacing(txt, kept)
    txt, cls = classes(txt, names, vname, layers)
    txt = class_via_spacing(txt, kept)
    txt = inset_boundary(txt, edge_um() + MARGIN - FR_EDGE_KEEP_UM)
    txt = grow_cutouts(txt, edge_um() + MARGIN - FR_EDGE_KEEP_UM)
    txt = canonical_order(txt)
    open(path, "w").write(txt)
    return cnt, cls


# Freerouting reads its settings from its user folder (Windows %APPDATA%\freerouting, Linux $XDG_CONFIG_HOME/freerouting).
# pipeline: every board gets its own folder (<board>/.freerouting), passed to the java run alone, so two boards' runs
# never share or rewrite one settings file, and the cloud (Linux) gets the same layer settings as the PC (the shared
# path was %APPDATA% only: on Linux the layer directions were never written). Seeded once from the user's own file.
FR_HOME = os.environ.get("FR_HOME") or os.path.join(PRJ, ".freerouting")     # route_trials: one folder per trial
FR_SETTINGS = os.path.join(FR_HOME, "freerouting", "freerouting.json")


def _user_settings():
    for d in (os.environ.get("APPDATA"), os.environ.get("XDG_CONFIG_HOME"), os.path.join(os.path.expanduser("~"), ".config")):
        p = os.path.join(d, "freerouting", "freerouting.json") if d else None
        if p and os.path.exists(p):
            return p
    return None


def fr_env():
    """The java run's environment: Freerouting's user folder is the board's own."""
    os.makedirs(os.path.dirname(FR_SETTINGS), exist_ok=True)
    if not os.path.exists(FR_SETTINGS):
        src = _user_settings()
        open(FR_SETTINGS, "w").write(open(src).read() if src else "{}\n")
    return dict(os.environ, APPDATA=FR_HOME, XDG_CONFIG_HOME=FR_HOME)


def layer_costs():
    """list 14 (cs_io): per-layer direction and trace costs that override the stack rule's, {canonical layer: (direction,
    preferred-way cost, wrong-way cost)}: placement.ROUTE_LAYER_COSTS, or FR_LAYER_COSTS for a trial
    ("B.Cu:vertical:1.5:6,F.Cu:horizontal:1:2"). cs_io's bottom layer is its GND pour with short jumpers: vertical only
    and dearer than the top, so the pour stays in unbroken vertical strips from the USB-C ports to the PUD connector."""
    out = dict(getattr(PL, "ROUTE_LAYER_COSTS", {}))
    for item in filter(None, os.environ.get("FR_LAYER_COSTS", "").split(",")):
        k, d, pc, wc = item.split(":")
        out[k] = (d, float(pc), float(wc))
    return out


def fr_layer_settings(names, layers):
    """Freerouting 2.5 ignores the DSN's autoroute_settings and alternates layer directions itself (L3 came out vertical).
    Its own settings file (router.layers) is honoured: write the stack rule there before every run - L3 horizontal, L4
    vertical (wrong way costs 5x), L1/L6 mild, plane layers not routable. A backup of the user's file is kept once."""
    import json
    fr_env()                                    # the board's own settings file, seeded once
    if not os.path.exists(FR_SETTINGS):
        return
    bak = FR_SETTINGS.replace(".json", ".backup-before-claude.json")
    if not os.path.exists(bak):
        open(bak, "w").write(open(FR_SETTINGS).read())
    j = json.load(open(FR_SETTINGS))
    out = []
    over = layer_costs()
    scale = RTR.dir_scale(RTR.current())        # a routing trial's wrong-way cost scale (route_trials.py)
    for kname in names:
        if kname not in layers:
            out.append({"name": names[kname], "routable": False})
            continue
        if kname in over:
            d, pc, wc = over[kname]
            out.append({"name": names[kname], "routable": True, "preferred_direction_horizontal": d == "horizontal",
                        "preferred_direction_trace_cost": pc, "undesired_direction_trace_cost": wc * scale})
            continue
        d = DIRECTION.get(kname, "horizontal" if kname == "F.Cu" else "vertical")
        strict = kname in DIRECTION
        out.append({"name": names[kname], "routable": True, "preferred_direction_horizontal": d == "horizontal",
                    "preferred_direction_trace_cost": 1.0,
                    "undesired_direction_trace_cost": (DIR_COST.get(kname, 5.0) if strict else 1.2) * scale})
    j.setdefault("router", {})["layers"] = out
    json.dump(j, open(FR_SETTINGS, "w"), indent=2)


# list 14: extra Freerouting settings for a pass, from placement.ROUTER_ARGS or FR_ARGS (a trial), as its own
# --router.<group>.<field>=<value> options (e.g. --router.costs.via_costs=20, --router.fanout.enabled=false)
ROUTER_ARGS = list(getattr(PL, "ROUTER_ARGS", ())) + os.environ.get("FR_ARGS", "").split()
import route_trials as RTR                  # noqa: E402  FR_TRIAL: one of route_trials.py's parallel trials
SES_SNAP_NM = 1000        # nm: the most a part may move in an SES import (the session's 0.1 um grid snaps it)


def restore_parts(b, at, name):
    """The SES import puts every footprint at its session position, on the DSN's 0.1 um grid: parts placed off that grid
    (cs_io's, from gate A's placer) moved by up to 0.05 um and the gate B lock refused the board (list 9 dry run). Put
    each part back exactly where it was; a larger move, a turn or a side change is a real move: stop."""
    back = 0
    for fp in b.GetFootprints():
        pos, rot, flip = at[fp.GetReference()]
        p = fp.GetPosition()
        d = max(abs(p.x - pos.x), abs(p.y - pos.y))
        drot = abs((fp.GetOrientation().AsDegrees() - rot + 180) % 360 - 180)
        if d > SES_SNAP_NM or drot > 1e-6 or fp.IsFlipped() != flip:
            raise SystemExit(f"{name}: the SES import moved {fp.GetReference()} by {d} nm / {drot:.3f} deg"
                             f"{' and flipped it' if fp.IsFlipped() != flip else ''}: a real move, stop")
        if d:
            fp.SetPosition(pos)
            back += 1
    if back:
        print(f"{name}: {back} part(s) put back exactly at their approved positions after the SES import's 0.1 um snap")


def main(name):
    nets, layers, passes = PASSES[name]
    # per-pass overrides (board.py STEP_ENV route_fr): FR_PASSES_<PASS>, FR_TIMEOUT_<PASS> (cs_probe's signals_first runs
    # ~9 min a pass with gate B's pours kept out and plateaus by pass ~13, so 35 passes never finished inside the limit)
    passes = int(os.environ.get(f"FR_PASSES_{name.upper()}", passes))
    os.makedirs(RT, exist_ok=True)
    b = load_board(PCB)
    if name == "all_incremental":
        import route_scripted as RSC
        for t in b.GetTracks():                # only the scripted nets and via-in-pad stay fixed
            t.SetLocked(bool(RSC.rule(t.GetNetname())) or (t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == "GND"
                                                             and t.GetWidth(pcbnew.F_Cu) == pcbnew.FromMM(0.5)
                                                             and t.GetDrill() == pcbnew.FromMM(0.25)))
    else:
        for t in b.GetTracks():                # everything already there is locked (gate B copper, earlier passes)
            t.SetLocked(True)
    if name == "capacity6":                    # probe only: free the plane layers so they really are routing space
        assert "PCB_FILE" in os.environ, "capacity probe runs on a trial copy only"
        for z in list(b.Zones()):
            if not z.GetIsRuleArea() and z.GetLayer() in (*ST["gnd_planes"], ST["power"]):
                b.Delete(z)
    before = {(t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetNetname()) for t in b.GetTracks()}
    names = {n: b.GetLayerName(l) for n, l in ST["canon"].items() if b.IsLayerEnabled(l)}
    dsn, ses = os.path.join(RT, f"{name}.dsn"), os.path.join(RT, f"{name}.ses")
    # FR_REUSE=1: a pass whose DSN comes out byte for byte as the last run's, with that run's session still there, takes
    # that session instead of routing again (Freerouting gives the same result from the same DSN: cs_probe's signal pass
    # matched pass for pass, ~2.5 h); a pass that differs in anything routes as usual
    old_dsn = open(dsn).read() if os.path.exists(dsn) else None
    old_ses = open(ses).read() if os.path.exists(ses) else None
    assert pcbnew.ExportSpecctraDSN(b, dsn)
    cnt, cls = patch_dsn(dsn, names, nets, layers, b)
    reuse = os.environ.get("FR_REUSE") == "1" and old_ses is not None and old_dsn == open(dsn).read()
    print(f"{name}: DSN keeps {cnt['kept']} nets on {layers}, drops {cnt['dropped']}; classes {cls}", flush=True)
    if not cnt["kept"]:
        print(f"{name}: no net to route in this pass", flush=True)
        return
    trial = RTR.current()
    if trial:                                  # route_trials.py: this run is trial k (its settings are a function of k)
        reuse = False
        txt = open(dsn).read()
        open(dsn, "w").write(RTR.shuffle_nets(txt, trial["order_seed"]))
        passes = RTR.passes(trial, passes)
        print(f"{name}: trial {trial['trial']} ({RTR.describe(trial)}), {passes} passes", flush=True)
    if os.environ.get("DSN_ONLY"):
        return
    fr_layer_settings(names, layers)
    # list 10: Freerouting's result differs run to run (three cs_io power passes gave 220-291
    # items and once left 3V3_AO and 3V3_IR open), so with FR_TRIES > 1 the pass is run again from the same board until
    # its own nets have no unconnected item, keeping the most complete try (power_patch.drc_nets counts them)
    tries = max(1, int(os.environ.get("FR_TRIES", "1")))
    pre = os.path.join(RT, f"{name}_pre.kicad_pcb")
    if tries > 1:
        save_board(pre, b)
    best = None
    for attempt in range(1, tries + 1):
        if attempt > 1:
            b = load_board(pre)
        if os.path.exists(ses):
            os.remove(ses)
        t0 = time.time()
        if reuse and attempt == 1:
            open(ses, "w").write(old_ses)
            print(f"{name}: same DSN as the last run; its session reused (FR_REUSE=1)", flush=True)
        # a crashed routing job leaves Freerouting's JVM idle for ever (2.5.0's fanout pass on cs_probe, 2026-10-16:
        # ArrayIndexOutOfBounds in Polyline.removeOverlaps, no session, no exit), so the run has a time limit
        limit = float(os.environ.get(f"FR_TIMEOUT_{name.upper()}", os.environ.get("FR_TIMEOUT", 600 + 240 * passes)))
        try:
            r = None if reuse and attempt == 1 else subprocess.run([toolpaths.java_exe(), "-jar", toolpaths.freerouting_jar(), "-de", dsn, "-do", ses,
                                "-mp", str(passes), *([f"--router.optimizer.max_threads={os.environ['FR_THREADS']}"] if os.environ.get("FR_THREADS") else []),
                                *ROUTER_ARGS, *RTR.router_args(trial), "--gui.enabled=false"],
                               capture_output=True, text=True, env=fr_env(), timeout=limit)
        except subprocess.TimeoutExpired:
            raise SystemExit(f"{name}: Freerouting ran past {limit:.0f} s (FR_TIMEOUT) and was stopped. A crashed routing job "
                             "leaves it idle: look for an ERROR in its own log (freerouting.log under its logs folder); "
                             "a crash in the fanout pass goes away with ROUTER_ARGS --router.fanout.enabled=false")
        log = (r.stdout + r.stderr).splitlines() if r is not None else []
        if r is not None:
            open(os.path.join(RT, f"{name}.log"), "w").write("\n".join(log) + "\n")
        print(f"freerouting {time.time() - t0:.0f} s;", " | ".join(l.split("INFO")[-1].strip()[:140] for l in log
                                                                if "stage completed" in l)[-800:])
        assert os.path.exists(ses), "Freerouting wrote no session"
        at = {fp.GetReference(): (fp.GetPosition(), fp.GetOrientation().AsDegrees(), fp.IsFlipped()) for fp in b.GetFootprints()}
        assert pcbnew.ImportSpecctraSES(b, ses), "SES import failed"
        restore_parts(b, at, name)
        # Freerouting necks tracks down at small pads: back up to the board minimum where that keeps every class
        # clearance (KiCad's shapes, no margin); cs_cam's second route widened 256 blindly and three of them came out
        # 0.7 um inside 0.13 mm. A neck of this pass that cannot widen is removed: route_finish rejoins its pair at
        # 0.12 mm or wider (cs_probe 184 x 86 route 1: LORA_BUSY kept two 0.063 mm necks between U7's LORA_DIO1 lead and
        # C22, below the fab minimum, and DRC failed track_width)
        widened, narrow, ko, cut = 0, [], PP.keepouts(b, boxes=False), []
        for t in b.GetTracks():
            if t.GetClass() == "PCB_TRACK" and t.GetWidth() < pcbnew.FromMM(MIN_TRACK):
                w0, net = t.GetWidth(), NN.bare(t.GetNetname())
                t.SetWidth(pcbnew.FromMM(MIN_TRACK))
                if PP.exact_violations(b, [t], net, clearance=lambda n, a=net: PP.pair_clearance(a, n), keep=ko):
                    t.SetWidth(w0)
                    narrow.append(f"{net} {pcbnew.ToMM(w0):.3f} mm at ({pcbnew.ToMM(t.GetStart().x):.2f}, "
                                  f"{pcbnew.ToMM(t.GetStart().y):.2f})")
                    if (t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetNetname()) not in before:
                        have = {track_key(c) for c in cut}
                        cut += [w for w in neck_wire(b, t, before) if track_key(w) not in have]
                else:
                    widened += 1
        for t in cut:
            b.Delete(t)
        print(f"{name}: widened {widened} necked-down tracks to {MIN_TRACK} mm" +
              (f"; {len(narrow)} too tight to widen ({len(cut)} of this pass removed for route_finish): " +
               "; ".join(narrow[:8]) if narrow else ""))
        new = 0
        for t in b.GetTracks():
            key = (t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetNetname())
            if key not in before:
                new += 1
            t.SetLocked(True)
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(PCB, b)
        print(f"{name}: {new} new track/via items, all copper locked")
        if tries == 1:
            break
        nets_json = os.path.join(RT, f"{name}_nets.json")
        left = 10 ** 6 if post_check(b, before) else \
            len(PP.drc_nets(PCB, cnt.get("nets", []), nets_json).get("unconnected_items", []))
        print(f"{name}: try {attempt}: {left} unconnected item(s) left on its {cnt['kept']} nets", flush=True)
        if best is None or left < best[0]:
            best = (left, attempt)
            shutil.copyfile(PCB, os.path.join(RT, f"{name}_best.kicad_pcb"))
        if left == 0:
            break
    if tries > 1 and best and best[1] != attempt:
        shutil.copyfile(os.path.join(RT, f"{name}_best.kicad_pcb"), PCB)
        b = load_board(PCB)
        print(f"{name}: kept try {best[1]} ({best[0]} unconnected item(s) on its nets)")
    bad = post_check(b, before)
    if bad and os.environ.get("FR_FIX_H2H") == "1":
        # list 14: Freerouting keeps no clearance between two vias of one net, so it can put them under the board's
        # hole-to-hole rule; such a new via and the new tracks ending on it come out, and route_finish.py joins what
        # that opens with the A* (which keeps the rule)
        moved = nudge_bad_vias(b, before)
        if moved:
            print(f"{name}: {len(moved)} of {len(bad)} via(s) under the hole-to-hole rule nudged clear with their tracks: "
                  + ", ".join(f"({x:.2f}, {y:.2f}) by {d:.3f} mm" for x, y, d in moved[:8]))
            bad = post_check(b, before)
        gone = drop_bad_vias(b, before)
        save_board(PCB, b)
        print(f"{name}: {len(bad)} new via(s) under the hole-to-hole rule taken out with {gone} track(s) ending on "
              f"them (route_finish rejoins): {bad[:6]}")
        bad = post_check(b, before)
    if bad:
        raise SystemExit(f"{name}: {len(bad)} new via(s) under the board's {PP.rules()['hole_to_hole']} mm hole-to-hole "
                         f"rule: {bad[:5]}")


NUDGE_MM = float(os.environ.get("FR_NUDGE_MM", "0.25"))     # mm: the furthest nudge_bad_vias moves a via


def track_key(x):
    """A track by what it is (KiCad's python wrappers change between GetTracks() calls; docs/02 section 73)."""
    return (x.GetClass(), x.GetStart().x, x.GetStart().y, x.GetEnd().x, x.GetEnd().y, x.GetNetname(), x.GetLayer())


NECK_WIRE_MM = float(os.environ.get("NECK_WIRE_MM", "3.0"))


def neck_wire(b, t, before, limit_mm=NECK_WIRE_MM):
    """The neck t and, when the whole wire it sits in is short, the rest of that wire: this pass's tracks of t's net on
    t's layer joined end to end, out to a pad, a via, a branch or copper laid before the pass. route_finish then lays the
    pair afresh under the exact rules. Taking the neck alone left two lead ends whose join could not keep the gap
    either (cs_ptz 2026-11-18: CPO_PAN's 0.095 mm neck beside C31's CPI pad, 30 V apart, stayed open). A wire longer than
    limit_mm keeps everything but the neck, as before."""
    key = track_key
    net, layer = t.GetNetCode(), t.GetLayer()
    mine = [x for x in b.GetTracks() if x.GetClass() == "PCB_TRACK" and x.GetNetCode() == net and x.GetLayer() == layer]
    ends = {}
    for x in mine:
        for p in (x.GetStart(), x.GetEnd()):
            ends.setdefault((p.x, p.y), []).append(x)
    stops = set()
    for v in b.GetTracks():
        if v.GetClass() == "PCB_VIA" and v.GetNetCode() == net:
            stops.add((v.GetPosition().x, v.GetPosition().y))
    pads = [q for q in b.GetPads() if q.GetNetCode() == net and q.IsOnLayer(layer)]

    def stop(pt):
        if pt in stops or len(ends.get(pt, ())) != 2:
            return True
        return any(q.HitTest(pcbnew.VECTOR2I(*pt)) for q in pads)
    wire, todo, length = [t], [(t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)], t.GetLength()
    while todo:
        pt = todo.pop()
        if stop(pt):
            continue
        for x in ends[pt]:
            if any(key(x) == key(w) for w in wire):
                continue
            if key(x)[:6] in before:
                return [t]
            wire.append(x)
            length += x.GetLength()
            if pcbnew.ToMM(length) > limit_mm:
                return [t]
            nxt = (x.GetEnd().x, x.GetEnd().y) if (x.GetStart().x, x.GetStart().y) == pt else (x.GetStart().x, x.GetStart().y)
            todo.append(nxt)
    return wire


def nudge_bad_vias(b, before):
    """cs_ptz route 2026-10-17: Freerouting left 22 vias 0.002-0.09 mm under the hole-to-hole rule, and taking them out
    left 11 links the A* could not rejoin. Each new via under the rule is moved instead, with the new same-net track ends
    on its centre, by the least step (0.01 mm steps up to NUDGE_MM; away from the nearest hole first, then the other 15
    directions of 22.5 degrees) whose via and tracks pass power_patch's exact check (clearance, hole to hole, hole
    clearance at KiCad's own rule, via in pad, keep-outs). When the nearest hole is another new via and no move of this
    one alone clears, the two are moved apart, each by half the step. What nothing clears is left for drop_bad_vias.
    Returns [(x, y, distance)]."""
    import math
    h2h = PP.rules()["hole_to_hole"] - 1e-3
    key = lambda t: (t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetNetname())
    uid = lambda o: o.m_Uuid.AsString()                # SWIG hands out a new wrapper each time: never `is`

    def holes():
        out = [(t.GetPosition(), t.GetDrillValue(), t) for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
        return out + [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y), p) for fp in b.GetFootprints()
                      for p in fp.Pads() if p.GetDrillSize().x > 0]

    def short(v, x, y, hs, skip=()):
        """(deficit mm, nearest offending hole centre, its item) of a via at (x, y) nm, or None when it keeps the rule;
        holes of the items in skip (and the via's own) are not counted."""
        worst, me = None, {uid(v), *skip}
        for q, d2, o in hs:
            if uid(o) in me:
                continue
            gap = pcbnew.ToMM(int(math.hypot(x - q.x, y - q.y))) - pcbnew.ToMM(v.GetDrillValue() + d2) / 2
            lim = hole_rule(True, o.GetClass() == "PCB_VIA") - 1e-3
            if gap < lim and (worst is None or lim - gap > worst[0]):
                worst = (lim - gap, q, o)
        return worst

    def ends_of(v, c):
        return [(t, put) for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and key(t) not in before
                and t.GetNetname() == v.GetNetname() for get, put in ((t.GetStart, t.SetStart), (t.GetEnd, t.SetEnd))
                if get() == c]

    def place(group, to):
        for (v, c, ends), p in zip(group, to):
            v.SetPosition(p)
            for t, put in ends:
                put(p)

    def clean(group):
        for v, c, ends in group:
            net = NN.bare(v.GetNetname())
            # KiCad's own clearance plus 2 um: the check uses KiCad's exact shapes, and power_patch's 0.02 mm margin
            # (kept for Freerouting's rounding) failed Freerouting's own legal 0.13-0.15 mm spacing on the moved tracks
            if PP.exact_violations(b, [v] + [t for t, _ in ends], net, clearance=lambda n: PP.pair_clearance(net, n) + 0.002):
                return False
        return True

    def at(c, d, a):
        return pcbnew.VECTOR2I(int(c.x + pcbnew.FromMM(d) * math.cos(a)), int(c.y + pcbnew.FromMM(d) * math.sin(a)))

    moved = []
    for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and key(t) not in before]:
        hs = holes()
        c = v.GetPosition()
        bad = short(v, c.x, c.y, hs)
        if bad is None:
            continue
        group = [(v, c, ends_of(v, c))]
        away = math.atan2(c.y - bad[1].y, c.x - bad[1].x)
        dirs = sorted((away + math.radians(22.5 * k) for k in range(16)),
                      key=lambda a: abs((a - away + math.pi) % (2 * math.pi) - math.pi))
        done = None
        step = 0.01
        while done is None and step <= NUDGE_MM + 1e-9:
            for a in dirs:
                p = at(c, step, a)
                if short(v, p.x, p.y, hs) is not None:
                    continue
                place(group, [p])
                if clean(group):
                    done = [(pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), step)]
                    break
                place(group, [c])
            step = round(step + 0.01, 3)
        o = bad[2]
        if done is None and o.GetClass() == "PCB_VIA" and key(o) not in before:
            oc = o.GetPosition()
            pair = group + [(o, oc, ends_of(o, oc))]
            step = 0.02
            while done is None and step <= 2 * NUDGE_MM + 1e-9:
                for a in dirs:
                    p, q = at(c, step / 2, a), at(oc, step / 2, a + math.pi)
                    gap = pcbnew.ToMM(int(math.hypot(p.x - q.x, p.y - q.y))) - pcbnew.ToMM(v.GetDrillValue() + o.GetDrillValue()) / 2
                    if gap < h2h or short(v, p.x, p.y, hs, {uid(o)}) or short(o, q.x, q.y, hs, {uid(v)}):
                        continue
                    place(pair, [p, q])
                    if clean(pair):
                        done = [(pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), step / 2), (pcbnew.ToMM(q.x), pcbnew.ToMM(q.y), step / 2)]
                        break
                    place(pair, [c, oc])
                step = round(step + 0.02, 3)
        if done:
            moved += done
    return moved


def drop_bad_vias(b, before):
    """Delete each new via that breaks the hole-to-hole rule (post_check) and the new tracks ending on it; returns the
    number of tracks deleted."""
    h2h = PP.rules()["hole_to_hole"] - 1e-3
    key = lambda t: (t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetNetname())
    v2v = v2v_rule() - 1e-3
    holes = [(t.GetPosition(), t.GetDrillValue(), v2v) for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    holes += [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y), h2h) for fp in b.GetFootprints()
              for p in fp.Pads() if p.GetDrillSize().x > 0]
    gone = 0
    for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and key(t) not in before]:
        pos, dr = v.GetPosition(), v.GetDrillValue()
        if not any(pcbnew.ToMM(int(((pos.x - q.x) ** 2 + (pos.y - q.y) ** 2) ** 0.5)) - pcbnew.ToMM(dr + d2) / 2 < lim
                   for q, d2, lim in holes if not (q.x == pos.x and q.y == pos.y)):
            continue
        for t in [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and key(t) not in before
                  and t.GetNetname() == v.GetNetname() and (t.GetStart() == pos or t.GetEnd() == pos)]:
            b.Delete(t)
            gone += 1
        holes = [(q, d2, lim) for q, d2, lim in holes if not (q.x == pos.x and q.y == pos.y)]
        b.Delete(v)
    return gone


if __name__ == "__main__":
    main(sys.argv[1])
