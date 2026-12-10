"""Gate B (power stage) for cs_core: planes, power islands, power/ground fan-out vias.

Stack from placement.stack(): rev A on 150 x 100 is 6 layers (2026-10-11): L2 solid GND, L5 the rail islands with a
3V3_AO fill round them, L1/L6 the outer layers. The 8-layer branch (L2 GND, L5 3V3_AO plane, L7 islands with a GND fill)
is still supported.

Starts every run from the frozen gate-A placement (gateA/cs_core_placement.kicad_pcb) so the result is reproducible and
the placement the owner reviewed is not touched. Writes cs_core.kicad_pcb. Run with KiCad's python.

Layer use (playbook default 6-layer stack, docs/08 section 4):
  L2 (In1.Cu)  solid GND, nothing else.
  L5 (In4.Cu)  one island per rail around each cluster of that rail's pads; 3V3_AO (pads all over the board) is the
               background plane; antenna keep-outs cut out of every layer. (List 11: no GND frame round the edge any
               more: its four pieces, ~255 mm2, had nothing tying them to GND; L2 already reaches the edge.)
  L1 / L6      power copper only where a plane cannot carry it: short wide links inside the power blocks (hot loops,
               battery path) as zones of the rail's net, added by power_links().
Every SMD pad on GND gets a stub + via to L2; every SMD pad of a rail with an island nearby gets a stub + via into it.
"""
import math
import json
import os
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import netnames as NN  # '/NAME' vs 'NAME' (list 4 item 6)
import placement as PL
import power_patch as PP
import fanout2

MM, TO = pcbnew.FromMM, pcbnew.ToMM
PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BOARD = PP.BOARD           # cs_core, or cs_io through its run.py (PCB_LIB): fast_stubs/power_fanout/gnd_pour use DST
SRC = os.path.join(PRJ, "gateA", f"{BOARD}_placement.kicad_pcb")
# gate A's link trial (pcb.py, board.GATE_A_LINK_TRIAL): the live placement into a scratch copy, before any approval
TRIAL = os.environ.get("LINK_TRIAL_SRC")
DST = os.environ.get("PCB_FILE", os.path.join(PRJ, f"{BOARD}.kicad_pcb"))
BX0, BY0, W, H, RC = 20.0, 20.0, PL.W, PL.H, PL.RCORNER

ST = PP.stack()            # placement.stack(); a 2-layer board (cs_io) gets its roles from power_patch.stack()
PWR = ST["power"]          # rail islands layer (L5 on the 6-layer stack, L7 on the 8-layer one; None on 2 layers)
TWO_LAYER_MSG = (
    "power_stage.py builds the inner planes of the 6/8-layer stack (L2 GND, L5 rail islands); {board} has {n} copper "
    "layers and no plane layer, so it does not apply. A 2-layer board's gate B is run_gate_b_io.sh: from the approved "
    "gate A copy, the UART crystal lines (route_fr.py xtal), the host supply rails on F.Cu and B.Cu (route_fr.py power), "
    "the VE side behind the isolation barrier (route_fr.py barrier), GND vias to the B.Cu pour (power_fanout.py), "
    "the F.Cu/B.Cu GND pours with stitching (gnd_pour.py), DRC, the summary, freeze-b.")
FRAME = 1.2            # mm of L5 GND between islands and the board edge
MARGIN = 1.0           # island margin round its pads
CLEAR = 0.4            # gap between islands of different nets
CLUSTER = 7.0          # pads of a rail closer than this (mm, centre to centre, chained) form one island
CHAMFER = 0.8
# board.py COPPER_OCTILINEAR: island outlines on the 0/45/90 degree grid only (copper_style zone_edge; cs_probe gate B:
# a chamfered inflate turned a 45 degree corner into 0.74 mm edges at 22.5 degrees): mitred clearance grows and only
# the square convex corners chamfered
OCTI = bool(BC.get("COPPER_OCTILINEAR", False))
GROW = pcbnew.CORNER_STRATEGY_ALLOW_ACUTE_CORNERS if OCTI else pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS
BACKGROUND = BC.get("ISLAND_BACKGROUND")        # board.py: the rail filling the island layer round the islands
# island rails in priority order (earlier wins overlaps). 3V3_AO is the background, not listed.
ISLAND_NETS = list(BC.get("ISLAND_NETS", []))   # board.py: island rails in priority order (earlier wins overlaps)
# corridors joining the clusters of a rail across the board on L5: (net, [(x, y) board frame points], width mm)
# a list of polylines instead of None draws those legs (board frame, mm); None joins the rail's two largest pad clusters.
# L5 GND islands under RF lines on L6 (stack rule: RF over solid ground): none on this board. Every part is on the top,
# so the nRF54 match chain and u.FL (u_nrf pin 34 -> l_nrf_m1..m3 -> r_nrf_pi -> j_nrf_ant) run on L1 over the solid L2 GND.
RF_GND_BOXES = list(BC.get("RF_GND_BOXES", []))
# 150 x 100 board (2026-10-11): the hand-drawn VSYS polyline of the 90 x 76 board is gone; both corridors join the two
# largest pad clusters of their rail (L-shaped). Redraw a polyline after the new gate A if VSYS needs more branches.
# 3V3_IR (list 9 F): a short L5 bridge under the 5V_SW L6 trunk for power_links' 3V3_IR trunk (vias at each end)
CORRIDORS = list(BC.get("ISLAND_CORRIDORS", []))   # board.py: (net, None or [polylines], width mm)
# board.py: island rails drawn by their corridors only, no pad-cluster rectangle (cs_probe: VIO's cluster spanned the
# probe front end, 45 x 18 mm, and 1V1's half the RP2350, so the 3V3 pins inside had no 3V3 under them)
CORRIDOR_ONLY = set(BC.get("ISLAND_CORRIDOR_ONLY", ()))
# board.py: [(rail, part role or reference, why)]: that rail gets no pad-cluster rectangle round the part's pads, its
# other clusters keep theirs (cs_probe gate B run 20: AVDD's rectangle round the ADS1220's pin 12 and its two decaps
# covered the IC's fan-out via row and pin 13, its 3V3 DVDD pin; pin 13's via in the island necked it to 0.45 mm).
# The pads there keep their L1 copper and the rail's links (power_join); the background plane fills under them.
CLUSTER_SKIP = [tuple(e[:2]) for e in BC.get("ISLAND_CLUSTER_SKIP", ())]


def _cluster_skip():
    """{rail: {reference}} from board.ISLAND_CLUSTER_SKIP, roles resolved through design.ROLE."""
    if not CLUSTER_SKIP:
        return {}
    try:
        from design import ROLE
    except ImportError:
        ROLE = {}
    out = {}
    for net, who in CLUSTER_SKIP:
        if net not in ISLAND_NETS or net in CORRIDOR_ONLY:
            raise SystemExit(f"power_stage: ISLAND_CLUSTER_SKIP names {net}, not a cluster-drawn rail of ISLAND_NETS")
        out.setdefault(net, set()).add(ROLE.get(who, who))
    return out


def K(x, y):
    return BX0 + x, BY0 + H - y


def Bf(kx, ky):
    return kx - BX0, H - (ky - BY0)


def ps_poly(pts):
    ps = pcbnew.SHAPE_POLY_SET(); ps.NewOutline()
    for x, y in pts:
        kx, ky = K(x, y); ps.Append(MM(kx), MM(ky))
    return ps


def board_ps(inset):
    """Board outline (rounded corners approximated) shrunk by inset, as a KiCad SHAPE_POLY_SET."""
    pts = []
    # a corner radius smaller than the inset leaves a square corner: with the radius itself the arc's radius went
    # negative and the outline crossed itself, one stray 0.2 mm zone per corner (the nRF54L15 compact fixture, RCORNER
    # 0.2 under the pour's 0.4 mm inset: eight "zones intersect" errors)
    r = max(RC, inset)
    for cx, cy, a0 in ((W - r, r, -90), (W - r, H - r, 0), (r, H - r, 90), (r, r, 180)):
        for k in range(9):
            a = math.radians(a0 + 90 * k / 8)
            pts.append((cx + (r - inset) * math.cos(a), cy + (r - inset) * math.sin(a)))
    return ps_poly(pts)


def chamfer_square(ps, c):
    """ps with each convex square corner of its outlines cut at 45 degrees, c mm along both edges (at most half of each
    edge); other corners (45 degree steps, concave corners) and the holes as they are, so a 0/45/90 outline stays one."""
    out = pcbnew.SHAPE_POLY_SET()
    for k in range(ps.OutlineCount()):
        o = ps.Outline(k)
        pts = [(o.CPoint(i).x, o.CPoint(i).y) for i in range(o.PointCount())]
        area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
        new = []
        for i, (x, y) in enumerate(pts):
            (px, py), (nx, ny) = pts[i - 1], pts[(i + 1) % len(pts)]
            ax, ay, bx, by = x - px, y - py, nx - x, ny - y
            la, lb = math.hypot(ax, ay), math.hypot(bx, by)
            cross = ax * by - ay * bx
            if la and lb and abs(ax * bx + ay * by) < 1e-3 * la * lb and cross * area > 0:     # square, convex
                d = min(MM(c), la / 2, lb / 2)
                new += [(x - ax / la * d, y - ay / la * d), (x + bx / lb * d, y + by / lb * d)]
            else:
                new.append((x, y))
        out.NewOutline()
        for x, y in new:
            out.Append(int(round(x)), int(round(y)))
        for h in range(ps.HoleCount(k)):
            out.AddHole(ps.Hole(k, h))
    return out


def rect_ps(x0, y0, x1, y1):
    return ps_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def add_zone(b, layer, net, ps, prio, name, clearance=0.25, full=True):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(NN.find(b, net))
    z.SetZoneName(name)
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(MM(clearance)); z.SetMinThickness(MM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if full else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(MM(0.25)); z.SetThermalReliefSpokeWidth(MM(0.3))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.AddOutline(ps.Outline(0))
    for h in range(ps.HoleCount(0)):
        o.AddHole(ps.Hole(0, h))
    b.Add(z)
    return z


def keepout_ps(b=None, layer=None):
    """Where no plane/pour copper goes (KiCad coordinates). With a board: every rule area on it that forbids copper
    pours - the board's own and every footprint's (fp.Zones(): module antennas, u.FL, Tag-Connect; cs_io's isolation
    gap under U6) - on `layer` (any layer when None), list 7 item 10.9. Without one (or as well): placement.keepouts()
    and the antenna boxes of placement.KEEPOUT_BOXES, all layers."""
    cut = pcbnew.SHAPE_POLY_SET()
    if b is not None:
        for z in list(b.Zones()) + [z for fp in b.GetFootprints() for z in fp.Zones()]:
            if not z.GetIsRuleArea() or not z.GetDoNotAllowZoneFills():
                continue
            if layer is not None and not z.IsOnLayer(layer):
                continue
            o = z.Outline()
            for i in range(o.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(o.Outline(i))
                cut.BooleanAdd(one)
    if hasattr(PL, "stack"):           # cs_io's placement.keepouts() needs its footprints: its areas come from the board
        for name, poly, layers in PL.keepouts():
            cut.BooleanAdd(ps_poly(poly))
    for x0, y0, x1, y1, side, tag, *_ in getattr(PL, "KEEPOUT_BOXES", []):
        if "antenna" in tag:
            cut.BooleanAdd(rect_ps(x0, y0, x1, y1))
    return cut


def rail_pads(b, net):
    out = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net and p.IsOnCopperLayer():
                bb = p.GetBoundingBox()
                (x0, y1), (x1, y0) = Bf(TO(bb.GetLeft()), TO(bb.GetTop())), Bf(TO(bb.GetRight()), TO(bb.GetBottom()))
                out.append((x0, y0, x1, y1, fp.GetReference()))
    return out


def clusters(boxes):
    """Single-linkage clusters of pad boxes (centre distance <= CLUSTER)."""
    n = len(boxes)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    cen = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in boxes]
    for i in range(n):
        for j in range(i + 1, n):
            if math.dist(cen[i], cen[j]) <= CLUSTER:
                parent[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(boxes[i])
    return list(groups.values())


def l5_islands(b, frame, cut):
    placed, made = [], []
    skip = _cluster_skip()
    unused = {(n, r) for n, refs in skip.items() for r in refs}
    for net in ISLAND_NETS:
        if net in CORRIDOR_ONLY:
            continue
        boxes = rail_pads(b, net)
        for cl in clusters(boxes):
            if len(cl) < 2:
                continue
            hit = {q[4] for q in cl} & skip.get(net, set())
            if hit:
                print(f"L5 islands: no {net} rectangle round {', '.join(sorted({q[4] for q in cl}))} "
                      f"(board.ISLAND_CLUSTER_SKIP {', '.join(sorted(hit))})")
                unused -= {(net, r) for r in hit}
                continue
            x0, y0 = min(q[0] for q in cl) - MARGIN, min(q[1] for q in cl) - MARGIN
            x1, y1 = max(q[2] for q in cl) + MARGIN, max(q[3] for q in cl) + MARGIN
            ps = rect_ps(x0, y0, x1, y1)
            made.append((net, ps))
    if unused:                         # a stale entry (the part moved off the rail's clusters, or was renamed) stops here
        raise SystemExit("power_stage: ISLAND_CLUSTER_SKIP matches no pad cluster: "
                         + ", ".join(f"{n} at {r}" for n, r in sorted(unused)))
    for net, pts, width in CORRIDORS:
        if pts:
            w = width / 2
            for line in pts:
                for (ax, ay), (cx, cy) in zip(line, line[1:]):
                    made.append((net, rect_ps(min(ax, cx) - w, min(ay, cy) - w, max(ax, cx) + w, max(ay, cy) + w)))
            continue
        cl = sorted(clusters(rail_pads(b, net)), key=lambda c: -len(c))
        if len(cl) >= 2:
            (ax, ay), (cx, cy) = [((sum((q[0] + q[2]) / 2 for q in c) / len(c)), (sum((q[1] + q[3]) / 2 for q in c) / len(c)))
                                  for c in cl[:2]]
            w = width / 2
            leg1 = rect_ps(min(ax, cx) - w, ay - w, max(ax, cx) + w, ay + w)          # horizontal, then vertical
            leg2 = rect_ps(cx - w, min(ay, cy) - w, cx + w, max(ay, cy) + w)
            leg1.BooleanAdd(leg2)
            made.append((net, leg1))
    for box in RF_GND_BOXES:
        made.append(("GND", rect_ps(*box)))
    # merge same-net shapes, then resolve overlaps in ISLAND_NETS order (RF ground first)
    merged = {}
    for net, ps in made:
        if net in merged:
            merged[net].BooleanAdd(ps)
        else:
            merged[net] = pcbnew.SHAPE_POLY_SET(ps)
    order = [n for n in ["GND"] + ISLAND_NETS if n in merged]
    out = {}
    taken = pcbnew.SHAPE_POLY_SET()
    for net in order:
        ps = merged[net]
        ps.BooleanIntersection(frame)
        if cut.OutlineCount():
            ps.BooleanSubtract(cut)
        if taken.OutlineCount():
            grown = pcbnew.SHAPE_POLY_SET(taken)
            grown.Inflate(MM(CLEAR), GROW, MM(0.005))
            ps.BooleanSubtract(grown)
        ps = chamfer_square(ps, CHAMFER) if OCTI else ps.Chamfer(MM(CHAMFER))
        ps.Simplify()
        if ps.OutlineCount():
            out[net] = ps
            taken.BooleanAdd(ps)
    return out, taken


def frozen_ok():
    """Gate B starts only from the approved placement: this board's entry in APPROVALS.json (board, outline, hash),
    not the last 'A' entry (list 5 item 6)."""
    import approvals
    h = approvals.check()
    print("gate B source = approved gate A placement", h[:12])
    approvals.install_rules(DST)               # gate B DRC runs under the frozen gate A rules (list 5 item 8)


def main():
    if PWR is None:                            # 2-layer board (cs_io): no planes to build (list 7 item 10.9)
        raise SystemExit(TWO_LAYER_MSG.format(board=BOARD, n=getattr(PL, "COPPER_LAYERS", 2)))
    if TRIAL:
        live = os.path.join(PRJ, f"{BOARD}.kicad_pcb")
        if os.path.abspath(DST) in (os.path.abspath(live), os.path.abspath(SRC)) or not os.environ.get("PCB_FILE"):
            raise SystemExit("LINK_TRIAL_SRC needs PCB_FILE, a scratch copy (never the board or its frozen copy)")
        print("gate A link trial: the power stage on a scratch copy of the live placement (nothing approved, nothing kept)")
        import approvals
        approvals.install_rules(DST, frozen=False)      # gate B's via rule and voltage spacing rules on the copy too
        b = load_board(TRIAL)
    else:
        frozen_ok()
        b = load_board(SRC)
    NN.require(b, ISLAND_NETS + [c[0] for c in CORRIDORS])
    allcu = list(ST["names"])
    cut = keepout_ps(b, ST["gnd_planes"][0])       # rule areas on L2 (a u.FL's or Tag-Connect's L1 area does not cut it)
    cut5 = keepout_ps(b, PWR)                      # ... and on the islands layer
    # ---- L2: solid GND
    l2 = board_ps(0.3)
    if cut.OutlineCount():
        l2.BooleanSubtract(cut)
    l2.Simplify()
    for k in range(l2.OutlineCount()):
        one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(l2.Outline(k))
        for gl in ST["gnd_planes"]:                 # L2: solid GND
            add_zone(b, gl, "GND", one, 0, f"{ST['names'][gl][:2]}_GND")
        for rl, rnet in ST.get("rail_planes", {}).items():   # L5: solid 3V3_AO plane
            add_zone(b, rl, rnet, one, 0, f"{ST['names'][rl][:2]}_{rnet}")
    # ---- L5: islands, 3V3_AO background, GND frame
    frame = board_ps(FRAME)
    islands, taken = l5_islands(b, frame, cut5)
    prio = 100
    report = []
    for net, ps in islands.items():
        for k in range(ps.OutlineCount()):
            one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(ps.Outline(k))
            for h in range(ps.HoleCount(k)):
                one.AddHole(ps.Hole(k, h))
            area = one.Area() / 1e12
            if area < 3.0:
                continue
            add_zone(b, PWR, net, one, prio, f"PWR:{net}")
            report.append((net, round(area, 1)))
            prio -= 1
    bg = board_ps(FRAME)
    if cut5.OutlineCount():
        bg.BooleanSubtract(cut5)
    grown = pcbnew.SHAPE_POLY_SET(taken)
    grown.Inflate(MM(CLEAR), GROW, MM(0.005))
    bg.BooleanSubtract(grown)
    bg.Simplify()
    for k in range(bg.OutlineCount()):
        one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(bg.Outline(k))
        for h in range(bg.HoleCount(k)):
            one.AddHole(bg.Hole(k, h))
        if one.Area() / 1e12 > 3.0:
            fill = ST.get("power_fill", BACKGROUND)       # 6 layers: 3V3_AO round the islands; 8: GND (3V3_AO has L5)
            add_zone(b, PWR, fill, one, 2, f"PWR:{fill}")
    # list 11 item 12: no GND frame on L5 (it was a ring from the edge to FRAME: four isolated pieces, nothing tied
    # them to GND, and L2 reaches the edge already)
    summary = {}
    for net, a in report:
        summary.setdefault(net, []).append(a)
    print("L5 islands:", {n: f"{len(a)}x {sum(a):.0f} mm2" for n, a in summary.items()})
    # ---- fan-out: GND -> L2, rails -> their L5 island (plane outlines as regions)
    regions = {}
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.GetLayer() in (PWR, *ST.get("rail_planes", {})) and NN.bare(z.GetNetname()) != "GND":
            regions.setdefault(NN.bare(z.GetNetname()), []).append(z.Outline())
    # keep-outs: rule areas (board + footprints) and the escape lanes of placement.KEEPOUT_BOXES (list 7 item 10.6: the
    # antenna boxes alone let the fan-out put vias in the U16 and U33 escape lanes)
    if os.environ.get("FANOUT", "1") != "0":   # FANOUT=0: planes only, the router makes every plane connection
        fanout2.fanout(b, keepouts=PP.keepouts(b), regions=regions, inside=lambda kx, ky: inside_board(*Bf(kx, ky), 0.6))
    vippo(b)
    # ---- fill and save
    filler = pcbnew.ZONE_FILLER(b)
    filler.Fill(b.Zones())
    save_board(DST, b)
    print("saved", DST)


# Filled-and-capped vias (VIPPO) are allowed in ONE pad only: the nRF54LM20A exposed pad (the owner, 2026-10-09, "yes I agree
# with all three"). Order note: the JLC order needs "via-in-pad, epoxy filled and capped". Everywhere else: no via in pad.
VIPPO_PADS = [("VQFN-52-1EP_6x6mm_P0.4mm_EP4.7x4.7mm", "53")]
import vias                                 # noqa: E402
VIPPO_N, VIPPO_PITCH = 4, 1.1
VIPPO_D, VIPPO_DRILL = vias.fit(0.5, 0.25)
# board.py VIPPO_ARRAY, for boards whose exposed pads are not the nRF54's (routed gate B: vippo.py); without it the
# table above applies. Either (n, pitch mm): an n x n array centred in every board.VIPPO_PAD pad (cs_cam's SG2002), or
# rows (role, pad, n, pitch): one array per pad, e.g. [("u_tmc_pan", "21", 3, 1.0), ("u_buck_5v", "13", 2, 1.2)] (cs_ptz);
# the rows' pads are VIPPO pads without a VIPPO_PAD entry (power_patch.VIPPO_LIST)
VIPPO_ARRAY = BC.get("VIPPO_ARRAY")


def vippo_specs():
    """[(role, pad, n, pitch)] from board.VIPPO_ARRAY (empty without it)"""
    if not VIPPO_ARRAY:
        return []
    if isinstance(VIPPO_ARRAY[0], (int, float)):
        n, pitch = VIPPO_ARRAY
        return [(r, pd, int(n), float(pitch)) for r, pd in PP.VIPPO_LIST]
    return [(r, str(pd), int(n), float(pitch)) for r, pd, n, pitch in VIPPO_ARRAY]


def vippo(b):
    if vippo_specs():
        return vippo_array(b)
    made = 0
    for fp in b.GetFootprints():
        fpname = str(fp.GetFPID().GetLibItemName())
        for name, padnum in VIPPO_PADS:
            if fpname != name:
                continue
            for p in fp.Pads():
                if p.GetNumber() != padnum:
                    continue
                c = p.GetPosition()
                for i in range(VIPPO_N):
                    for j in range(VIPPO_N):
                        dx = (i - (VIPPO_N - 1) / 2) * VIPPO_PITCH
                        dy = (j - (VIPPO_N - 1) / 2) * VIPPO_PITCH
                        v = pcbnew.PCB_VIA(b)
                        v.SetPosition(pcbnew.VECTOR2I(c.x + MM(dx), c.y + MM(dy)))
                        v.SetWidth(MM(VIPPO_D)); v.SetDrill(MM(VIPPO_DRILL)); v.SetNet(p.GetNet())
                        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                        b.Add(v); made += 1
    print(f"VIPPO: {made} filled/capped vias in the nRF54 exposed pad")


def vippo_array(b):
    """board.VIPPO_ARRAY: an n x n array of locked vias centred in each pad it names, every via inside its pad by half a
    via; stops on a pad that is missing, ambiguous or too small. Returns the count."""
    try:
        from design import ROLE
    except ImportError:
        ROLE = {}
    made = 0
    for role, pad, n, pitch in vippo_specs():
        ref = ROLE.get(role, role)          # a role from design.py, or a reference designator
        pads = [p for fp in b.GetFootprints() if fp.GetReference() == ref for p in fp.Pads() if p.GetNumber() == pad]
        if len(pads) != 1:
            raise SystemExit(f"VIPPO: board.VIPPO_ARRAY {role} ({ref}) pad {pad} matched {len(pads)} pads, not 1")
        p = pads[0]
        if not PP.vippo_pad(p):
            raise SystemExit(f"VIPPO: {ref}.{pad} is not a VIPPO pad (power_patch.VIPPO_LIST); the via-in-pad checks "
                             "would fail it")
        bb = p.GetBoundingBox()
        span = (n - 1) * pitch + VIPPO_D
        if span > min(bb.GetWidth(), bb.GetHeight()) / 1e6:
            raise SystemExit(f"VIPPO: a {n} x {n} array at {pitch} mm ({span:.2f} mm) does not fit {ref}.{pad}")
        c = p.GetPosition()
        for i in range(n):
            for j in range(n):
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(c.x + MM((i - (n - 1) / 2) * pitch), c.y + MM((j - (n - 1) / 2) * pitch)))
                v.SetWidth(MM(VIPPO_D)); v.SetDrill(MM(VIPPO_DRILL)); v.SetNet(p.GetNet())
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                v.SetLocked(True)
                b.Add(v); made += 1
        print(f"VIPPO: {n * n} filled/capped vias in {ref}.{pad} ({n} x {n} at {pitch} mm)")
    return made


def inside_board(x, y, m=0.0):
    if not (m <= x <= W - m and m <= y <= H - m):
        return False
    for cx, cy in ((RC, RC), (W - RC, RC), (RC, H - RC), (W - RC, H - RC)):
        if ((x < cx) if cx == RC else (x > cx)) and ((y < cy) if cy == RC else (y > cy)) and math.hypot(x - cx, y - cy) > RC - m:
            return False
    return True


if __name__ == "__main__":
    main()
