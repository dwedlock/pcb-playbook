"""Build cs_core.kicad_pcb for gate A: outline, mounting holes, 6-layer default stack, net classes, parts placement,
antenna keep-outs. NO copper (no tracks, no zones): routing waits for the owner's gate-A approval.

Run after gen_sch.py and `kicad-cli sch export netlist --format kicadsexpr -o cs_core.net cs_core.kicad_sch`.
Frame: board coordinates, origin at the lower-left board corner, x right, y UP (placement.py uses it); K() converts
to KiCad page coordinates (y down).
"""
import json
import math
import os
import re
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew
import sexp
from design import ROLE, PARTS, BOARD
import netnames as NN
import placement as PL

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NAME = BOARD["name"]
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
import vias                                  # noqa: E402  signal via sizes and their DRC floor (the owner 2026-10-17)
import house_rules                            # noqa: E402  JLC limits in board setup and the .kicad_dru
import density                                # noqa: E402  the board's density profile (docs/12-compact-boards.md)
PLACE_EDGE = density.get("place_edge")          # mm: an auto-placed courtyard keeps this far from the board edge
PART_GAP = density.get("part_gap")              # mm: extra room round every auto-placed courtyard (taken twice)
KFP = toolpaths.kicad_footprints()
BX0, BY0 = 20.0, 20.0
W, H, RC = PL.W, PL.H, PL.RCORNER
MM = pcbnew.FromMM
INV = {v: k for k, v in ROLE.items()}
FAN_ICS = set()                       # roles whose fan-out gen_pcb planned at placement (fanout_ic.py)
NUDGED = {}                           # role -> (dx, dy, rot) board frame: small parts moved out of an IC's fan-out
NUDGE_LOG = []
ESCAPE_BAD = []                        # fanout_ic.escape_check problems: pins with no way out on the top layer


def K(x, y):
    return BX0 + x, BY0 + H - y


def B(kx, ky):
    return kx - BX0, H - (ky - BY0)


COPPER = getattr(PL, "COPPER_LAYERS", 6)
LAYER_NAMES = ({pcbnew.F_Cu: "L1_Top_Signal_Parts", pcbnew.In1_Cu: "L2_GND", pcbnew.In2_Cu: "L3_Signal_H",
                pcbnew.In3_Cu: "L4_Signal_V", pcbnew.In4_Cu: "L5_Power_Islands", pcbnew.B_Cu: "L6_Bottom_Signal_Parts"}
               if COPPER == 6 and not hasattr(PL, "stack") else PL.stack()["names"] if COPPER in (4, 6, 8)
               else {pcbnew.F_Cu: "L1_Top_Signal_Parts", pcbnew.B_Cu: "L2_Bottom_GND_Jumpers"})


def setup_layers(b):
    b.SetCopperLayerCount(COPPER)
    ls = b.GetEnabledLayers()
    for layer in (pcbnew.User_1, pcbnew.User_2):
        ls.AddLayer(layer)
    b.SetEnabledLayers(ls)
    for layer, name in LAYER_NAMES.items():
        b.SetLayerName(layer, name)
    b.SetLayerName(pcbnew.User_1, "Groups")
    b.SetLayerName(pcbnew.User_2, "Ratsnest")
    if COPPER == 6:
        b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
        b.SetLayerType(pcbnew.In4_Cu, pcbnew.LT_POWER)
    if COPPER in (4, 6, 8) and hasattr(PL, "stack"):
        st = PL.stack()
        for layer in (*st["gnd_planes"], st["power"]):
            if layer is not None:                    # cs_io 4 layers: no rail-island layer
                b.SetLayerType(layer, pcbnew.LT_POWER)


# ---------------------------------------------------------------- net classes (design data -> .kicad_pro)
def write_rules():
    jlc_rules()
    import netclasses                     # net classes resolved to the netlist's real names ('/NAME' vs 'NAME')
    netclasses.write(os.path.join(PRJ, f"{NAME}.kicad_pro"))
    p = os.path.join(PRJ, f"{NAME}.kicad_pro")
    j = json.load(open(p, encoding="utf-8"))
    # gen_pcb edits library footprints on purpose (silk widened/trimmed to JLC's minimums): not a library mismatch
    j["board"]["design_settings"].setdefault("rule_severities", {})["lib_footprint_mismatch"] = "ignore"
    r = j["board"]["design_settings"]["rules"]
    # JLC's floor lives here (board setup), NOT as an unconditional .kicad_dru rule: in DRC the last matching custom
    # rule wins, so a blanket 0.09 mm rule would override every net-class clearance (list 4 item 7; house_rules.py)
    house_rules.board_setup(r, *vias.floor(), edge=density.get("edge"))  # 0.35/0.2 mm, or 0.25/0.15 with FINE_VIA_APPROVED (vias.py)
    # a board may set a setup check its own classes need (cs_cam: min_connection 0.1 mm for its FinePitch 0.1 mm lines,
    # which the template's 0.127 mm would flag one by one; JLC's floor is 0.09 mm)
    r.update(getattr(PL, "BOARD_RULES", {}))
    open(p, "w", encoding="utf-8", newline=chr(10)).write(json.dumps(j, indent=2))


# ---------------------------------------------------------------- netlist + footprints
def load_netlist():
    n = sexp.parse(open(os.path.join(PRJ, f"{NAME}.net"), encoding="utf-8").read())
    comps = {}
    for c in sexp.find(sexp.first(n, "components"), "comp"):
        comps[sexp.first(c, "ref")[1]] = dict(value=sexp.first(c, "value")[1], footprint=sexp.first(c, "footprint")[1],
                                             uuid=sexp.first(c, "tstamps")[1])
    padnet = {}
    for net in sexp.find(sexp.first(n, "nets"), "net"):
        name = sexp.first(net, "name")[1]
        for node in sexp.find(net, "node"):
            padnet[(sexp.first(node, "ref")[1], sexp.first(node, "pin")[1])] = name
    return comps, padnet


def lib_path(lib):
    """The board's own library, a library board.FP_LIBS names (e.g. a sibling board's cable headers), else KiCad's."""
    d = BC.fp_lib_dirs().get(lib)
    if d and os.path.isdir(d):
        return d
    return os.path.join(KFP, lib + ".pretty")


def courtyard_boxes(fp):
    """One box per courtyard outline (a footprint may have several, e.g. the mikroBUS socket's two header strips)."""
    ps = fp.GetCourtyard(pcbnew.F_CrtYd if not fp.IsFlipped() else pcbnew.B_CrtYd)
    out = []
    for i in range(ps.OutlineCount()):
        ln = ps.Outline(i)
        pts = [B(pcbnew.ToMM(ln.CPoint(k).x), pcbnew.ToMM(ln.CPoint(k).y)) for k in range(ln.PointCount())]
        out += slabs(pts)
    return out or [courtyard(fp)]


def slabs(pts):
    """Split a (rectilinear) polygon into horizontal slabs of rectangles: exact for the stepped courtyards KiCad draws
    round module antennas, conservative (bounding box per slab) for anything else."""
    ys = sorted({round(p[1], 4) for p in pts})
    if len(pts) <= 4 or len(ys) < 2:
        xs = [p[0] for p in pts]
        return [(min(xs), min(p[1] for p in pts), max(xs), max(p[1] for p in pts))]
    edges = list(zip(pts, pts[1:] + pts[:1]))
    out = []
    for ya, yb in zip(ys, ys[1:]):
        ym = (ya + yb) / 2
        xs = sorted(a[0] + (ym - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in edges
                    if (a[1] - ym) * (b[1] - ym) < 0)
        for x0, x1 in zip(xs[0::2], xs[1::2]):
            out.append((x0, ya, x1, yb))
    return out


def pads_box(fp):
    xs, ys = [], []
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        xs += [pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())]; ys += [pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())]
    x0, y0 = B(min(xs), max(ys)); x1, y1 = B(max(xs), min(ys))
    return x0, y0, x1, y1


def pad_boxes(fp):
    """[(pad number, net name, (x0, y0, x1, y1))] in board coordinates (copper bounding box)."""
    out = []
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        x0, y0 = B(pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetBottom()))
        x1, y1 = B(pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetTop()))
        out.append((p.GetNumber(), p.GetNetname(), (x0, y0, x1, y1)))
    return out


def box_gap(a, c):
    dx = max(0.0, c[0] - a[2], a[0] - c[2])
    dy = max(0.0, c[1] - a[3], a[1] - c[3])
    return math.hypot(dx, dy)


def pin_gap(fps, role):
    """Bounding-box gap (mm, between pad bounding boxes, not copper; list 9 item 21) from a pin-anchored part to its pin
    (placement.ANCHOR role -> (target, pad[, limit])): the part's pad on the pin's net to that pad; for a crystal also its other pad to the nearest target pad on that net. Returns the worst of these, or None when the part shares no net with the pin."""
    spec = PL.ANCHOR[role]
    tgt, pin = spec[0], spec[1]
    tp = pad_boxes(fps[tgt])
    pin_pads = [bx for n, net, bx in tp if n == pin]
    if not pin_pads:
        return None
    pin_net = next(net for n, net, bx in tp if n == pin)
    worst = None
    for n, net, bx in pad_boxes(fps[role]):
        if not net or net == "GND":
            continue
        if net == pin_net:
            g = min(box_gap(bx, pb) for pb in pin_pads)
        elif not ROLE[role].startswith("Y"):
            continue                       # a cap's other net (BTST-SW, feed-forward) is routed, not anchored
        else:
            others = [pb for _, tn, pb in tp if tn == net]
            if not others:
                continue
            g = min(box_gap(bx, pb) for pb in others)
        worst = g if worst is None else max(worst, g)
    return worst


def _centre(bx):
    return ((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2)


RF_NETS = {NN.bare(n) for n in PL.NETCLASSES.get("RF50", {}).get("nets", [])}   # cs_io has no RF50 class


def rf_chain(role):
    """A part in an RF match chain: anchored to a passive's pad on an RF50 net."""
    spec = PL.ANCHOR.get(role)
    if not spec or not isinstance(spec[0], str) or re.match(r"(U|Q|Y|K|J|SW|F)\d", ROLE[spec[0]]):
        return False
    net = PARTS[ROLE[spec[0]]]["pins"].get(spec[1])
    return net in RF_NETS


def chain_series(role):
    """True for a two-terminal series part in an RF chain (neither pad on GND)."""
    if not rf_chain(role):
        return False
    nets = [n for n, net in PARTS[ROLE[role]]["pins"].items() if net and net != "GND"]
    return len(nets) == 2


def points_away(fps, role):
    """A series chain part must point along the chain: its out-pad (the net it does not share with the anchor pad)
    at least 0.2 mm further from the anchor pad than its in-pad (an RF node must not loop back round the part)."""
    spec = PL.ANCHOR[role]
    tp = {n: bx for n, net, bx in pad_boxes(fps[spec[0]])}
    if spec[1] not in tp:
        return True
    anet = next(net for n, net, bx in pad_boxes(fps[spec[0]]) if n == spec[1])
    ax, ay = _centre(tp[spec[1]])
    din = dout = None
    for n, net, bx in pad_boxes(fps[role]):
        if not net or net == "GND":
            continue
        d = math.hypot(_centre(bx)[0] - ax, _centre(bx)[1] - ay)
        if net == anet:
            din = d
        else:
            dout = d
    return din is None or dout is None or dout >= din + 0.2


def faces_pad(fps, role):
    """The target's anchored pad is the target pad nearest this part (an RF part sits at the pad it belongs to)."""
    spec = PL.ANCHOR[role]
    tp = pad_boxes(fps[spec[0]])
    mine = [bx for _, net, bx in pad_boxes(fps[role]) if net and net != "GND"]
    if not mine:
        return True
    dist = {n: min(box_gap(bx, m) for m in mine) for n, net, bx in tp if net and net != "GND"}
    if spec[1] not in dist:
        return True
    others = [v for k, v in dist.items() if k != spec[1]]
    return not others or dist[spec[1]] < min(others) - 0.05          # strictly nearer: no pass on a tie (list 4)


def rf_conflicts(fps, role):
    """RF chain part: (1) its RF pad on the anchor net is nearer the anchor pad than any OTHER RF net's pad (no node loops
    round a neighbour), and (2) the straight line from that pad to the anchor pad clips no third pad. [] when clean."""
    spec = PL.ANCHOR[role]
    tp = {n: (net, bx) for n, net, bx in pad_boxes(fps[spec[0]])}
    if spec[1] not in tp:
        return []
    anet, abx = tp[spec[1]]
    mine = [bx for _, net, bx in pad_boxes(fps[role]) if net == anet]
    if not mine:
        return []
    my = mine[0]
    out = []
    g_own = box_gap(my, abx)
    key = (role, spec[0])
    if key not in _NEAR:                      # other parts do not move while one part is searched: pads near the anchor
        cx, cy = _centre(abx)
        _NEAR[key] = [(orole, pad_boxes(ofp)) for orole, ofp in fps.items() if orole != role
                      and box_gap(courtyard(ofp), (cx - 6, cy - 6, cx + 6, cy + 6)) == 0]
    near = _NEAR[key]
    for orole, pads in near:
        for n, net, bx in pads:
            if not net or net == "GND" or net == anet:
                continue
            if bare_net(net) in RF_NETS and box_gap(my, bx) < g_own + 0.05:     # same 0.05 mm margin as faces_pad
                out.append(f"its {bare_net(anet)} pad is nearer {ROLE[orole]} pad {n} ({bare_net(net)})")
    (ax, ay), (bx_, by_) = _centre(my), _centre(abx)
    for orole, pads in near:
        if orole == spec[0]:
            continue
        for n, net, bx in pads:
            g = (bx[0] - 0.1, bx[1] - 0.1, bx[2] + 0.1, bx[3] + 0.1)
            if _clip_out((ax, ay), (bx_, by_), g):
                out.append(f"its line to {ROLE[spec[0]]}.{spec[1]} clips {ROLE[orole]} pad {n}")
    return out


_NEAR = {}


def bare_net(n):
    return NN.bare(n)


def chain_check(fps):
    _NEAR.clear()                             # final positions
    """RF chains (parts anchored to a passive's RF pad): the part must sit at the pad it is anchored to, i.e. that pad
    of the target faces it (nearer than the target's other pads), and series parts point away (points_away)."""
    bad = []
    for role, spec in PL.ANCHOR.items():
        if role not in fps or not isinstance(spec[0], str) or spec[0] not in fps:
            continue
        if not rf_chain(role):
            continue
        tp = pad_boxes(fps[spec[0]])
        mine = [bx for _, net, bx in pad_boxes(fps[role]) if net and net != "GND"]
        if not mine:
            continue
        dist = {n: min(box_gap(bx, m) for m in mine) for n, net, bx in tp if net and net != "GND"}
        if spec[1] in dist and dist[spec[1]] > min(dist.values()) + 1e-6:
            bad.append(f"{ROLE[role]} ({role}) faces {ROLE[spec[0]]} pad {min(dist, key=dist.get)}, not pad {spec[1]}")
        if chain_series(role) and not points_away(fps, role):
            bad.append(f"{ROLE[role]} ({role}) points back toward {ROLE[spec[0]]}")
        if not faces_pad(fps, role):
            bad.append(f"{ROLE[role]} ({role}) is not strictly nearest {ROLE[spec[0]]} pad {spec[1]}")
        bad += [f"{ROLE[role]} ({role}): {c}" for c in rf_conflicts(fps, role)]
    print(f"chain check: {len(bad)} problem(s)")
    for b_ in bad:
        print("  FAIL", b_)
    return bad


def pin_rows(fps):
    """placement.PIN_CHECK rows (list 7 item 7): (part role, target role, target pin, limit mm) for parts other than caps
    and crystals (series resistors, straps, the nRF DC/DC inductor) that must stay at a pin. Gap = BOUNDING-BOX gap (mm)
    between the part's pad on the pin's net and the pin's pad (pad copper bounding boxes, as pin_gap; the copper gap is
    the same or larger). 'faces' = the net of the part's pad nearest the pin: it must be the pin's own net (R76 had its
    GND pad toward U16 pin 26 once). Returns (rows, bad)."""
    rows, bad = [], []
    for spec in getattr(PL, "PIN_CHECK", []):
        role, tgt, pin, lim = spec[:4]
        check_faces = spec[4] if len(spec) > 4 else True     # off for a multi-line part (an ESD array)
        if role not in fps or tgt not in fps:
            bad.append({"role": role, "ref": ROLE.get(role, role), "to": f"{tgt}.{pin}", "why": "part missing"})
            continue
        tp = [(net, bx) for n, net, bx in pad_boxes(fps[tgt]) if n == pin]
        if not tp:
            bad.append({"role": role, "ref": ROLE[role], "to": f"{ROLE[tgt]}.{pin}", "why": "no such pin"})
            continue
        pnet = tp[0][0]
        mine = [(net, min(box_gap(bx, pb) for _, pb in tp)) for n, net, bx in pad_boxes(fps[role]) if n]
        on_net = [g for net, g in mine if net == pnet]
        faces = min(mine, key=lambda m: m[1])[0] if mine else ""
        g = min(on_net) if on_net else None
        row = {"role": role, "ref": ROLE[role], "to": f"{ROLE[tgt]}.{pin}", "net": bare_net(pnet),
               "gap_mm": None if g is None else round(g, 2), "limit_mm": lim, "faces": bare_net(faces)}
        rows.append(row)
        if not check_faces:
            row["faces"] = "(not checked)"
        if g is None or g > lim + 1e-6 or (check_faces and faces != pnet):
            bad.append(row)
    print(f"pin-limit rows (bounding-box gaps, list 7 item 7): {len(rows)} parts, {len(bad)} over their limit or facing "
          f"the pin with another net")
    for r in rows:
        print(f"  {'FAIL' if r in bad else 'ok  '} {r['ref']:5} {r['role']:15} -> {r['to']:7} {r.get('net', ''):14} gap "
              f"{r.get('gap_mm')} mm (limit {r.get('limit_mm')}), facing pad {r.get('faces')}")
    for r in bad:
        if r not in rows:
            print(f"  FAIL {r['ref']} -> {r['to']}: {r['why']}")
    return rows, bad


def pin_check(fps):
    """Every capacitor or crystal in placement.ANCHOR with a pin anchor: gap <= its limit (PIN_LIMIT by default). The gap
    is the BOUNDING-BOX gap between pad copper boxes (pin_gap), not a copper-to-copper distance: for a part at an angle
    to the pin the copper gap is larger (L11: 3.23 mm bounding box, 3.29 mm copper)."""
    rows, bad = [], []
    for role, spec in PL.ANCHOR.items():
        if isinstance(spec[0], (int, float)) or role not in fps:
            continue
        ref = ROLE[role]
        if not re.match(r"(C|Y)\d", ref):
            continue
        lim = spec[2] if len(spec) > 2 else getattr(PL, "PIN_LIMIT", 1.5)
        if spec[0] in FAN_ICS:            # a fanned IC's decap sits outside its via rows (fanout_ic.py)
            lim += BC.get("FANOUT_CAP_EXTRA", 0.5)
        g = pin_gap(fps, role)
        row = {"role": role, "ref": ref, "to": f"{ROLE[spec[0]]}.{spec[1]}", "gap_mm": None if g is None else round(g, 2),
               "limit_mm": lim}
        rows.append(row)
        if g is None or g > lim + 1e-6:
            bad.append(row)
    rows.sort(key=lambda r: -(r["gap_mm"] or 99))
    print(f"pin-anchor check (bounding-box gaps): {len(rows)} caps/crystals, {len(bad)} over their limit")
    for r in bad:
        print(f"  FAIL {r['ref']:5} {r['role']:16} -> {r['to']:9} gap {r['gap_mm']} mm > {r['limit_mm']} mm")
    return rows, bad


def keepout_check(fps):
    """Every part's courtyard against every placement.KEEPOUT_BOXES box it is not allowed in (list 6 item 5): hand-placed
    PLACE parts as well as auto-placed ones (the auto-placer only keeps auto-placed parts out). Returns problems."""
    bad = []
    for box in getattr(PL, "KEEPOUT_BOXES", []):
        x0, y0, x1, y1, side, tag = box[:6]
        allowed = set(box[6]) if len(box) > 6 else set()
        for role, fp in fps.items():
            if role in allowed:
                continue
            tht = any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads())
            fside = "B" if fp.IsFlipped() else "F"
            if not (side == "both" or tht or side == fside):
                continue
            for a, c, d, e in courtyard_boxes(fp):
                ox, oy = min(d, x1) - max(a, x0), min(e, y1) - max(c, y0)
                if ox > 1e-6 and oy > 1e-6:
                    bad.append(f"{ROLE[role]} ({role}) is {ox:.2f} x {oy:.2f} mm inside keep-out '{tag}'")
                    break
    print(f"keep-out check (every part, hand-placed included): {len(bad)} problem(s)")
    for b_ in bad:
        print("  FAIL", b_)
    return bad


MOUTH_CLEAR = 8.0      # mm in front of a side-entry mouth kept free of courtyards and of the case (list 8 item 2)


def side_entry_report(fps):
    """Side-entry connectors (placement.SIDE_ENTRY: role -> mouth direction at rotation 0 in the board frame, as the part
    lies on its own side; put() flips a bottom part once, then sets its angle, so the same rotation applies): which way
    each mouth faces and the clear distance from the mouth face, across the courtyard's width, to the nearest courtyard
    on the same side (and to the through-hole pads of parts on the other side), to the board edge and to the case wall
    (placement.CASE_WALLS: mm past that board edge; cs_io's lower edge stands on the floor).
    List 8 item 2: a problem when a courtyard, a through-hole pad or the case wall is within MOUTH_CLEAR of the mouth,
    unless placement.SIDE_ENTRY_DEPTH gives that connector its own recorded depth; and when a connector footprint named
    '_Horizontal' is not in SIDE_ENTRY (a side-entry part left out of the check). Returns (rows, problems)."""
    out, bad = [], []
    dirs = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}
    names = {(1, 0): "right (+x)", (-1, 0): "left (-x)", (0, 1): "top (+y)", (0, -1): "bottom (-y)"}
    walls = {(1, 0): "right", (-1, 0): "left", (0, 1): "top", (0, -1): "bottom"}
    se = getattr(PL, "SIDE_ENTRY", {})
    for role, fp in fps.items():
        if re.match(r"J\d", ROLE[role]) and "_Horizontal" in str(fp.GetFPID().GetLibItemName()) and role not in se:
            bad.append(f"{ROLE[role]} ({role}) is a side-entry footprint not in placement.SIDE_ENTRY")
            print(f"  FAIL side-entry {ROLE[role]} ({role}): not in placement.SIDE_ENTRY")
    for role, d0 in se.items():
        if role not in fps:
            continue
        fp = fps[role]
        a = math.radians(fp.GetOrientationDegrees())
        ux, uy = dirs[d0]
        vx, vy = round(ux * math.cos(a) - uy * math.sin(a)), round(ux * math.sin(a) + uy * math.cos(a))
        x0, y0, x1, y1 = courtyard(fp)
        if (vx, vy) == (1, 0):
            face, lo, hi, edge = x1, y0, y1, W - x1
        elif (vx, vy) == (-1, 0):
            face, lo, hi, edge = x0, y0, y1, x0
        elif (vx, vy) == (0, 1):
            face, lo, hi, edge = y1, x0, x1, H - y1
        else:
            face, lo, hi, edge = y0, x0, x1, y0
        near, who = None, None
        for orole, ofp in fps.items():
            if orole == role:
                continue
            if ofp.IsFlipped() == fp.IsFlipped():
                boxes = courtyard_boxes(ofp)
            else:                                   # the other side: only its through-hole pads come through
                boxes = [pb[2] for p, pb in zip(ofp.Pads(), pad_boxes(ofp))
                         if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)]
            for b0, b1, b2, b3 in boxes:
                if vx:
                    if b3 <= lo or b1 >= hi:
                        continue
                    dist = (b0 - face) if vx > 0 else (face - b2)
                else:
                    if b2 <= lo or b0 >= hi:
                        continue
                    dist = (b1 - face) if vy > 0 else (face - b3)
                if dist >= -0.05 and (near is None or dist < near):
                    near, who = dist, ROLE[orole]
        wall = getattr(PL, "CASE_WALLS", {}).get(walls[(vx, vy)])
        need, why = getattr(PL, "SIDE_ENTRY_DEPTH", {}).get(role, (MOUTH_CLEAR, None))
        row = {"role": role, "ref": ROLE[role], "mouth": names[(vx, vy)],
               "to_part_mm": None if near is None else round(near, 2), "part": who,
               "to_edge_mm": round(edge, 1), "to_wall_mm": None if wall is None else round(edge + wall, 1),
               "need_mm": need, "depth_note": why}
        row["ok"] = (near is None or near >= need - 1e-6) and (wall is None or edge + wall >= need - 1e-6)
        out.append(row)
        print(f"side-entry {row['ref']:4} {role:8} mouth {row['mouth']:11}: clear {row['to_part_mm']} mm to the nearest "
              f"part in front ({who or 'none'}), {row['to_edge_mm']} mm to the edge, {row['to_wall_mm']} mm to the wall; "
              f"needs {need} mm{' (' + why + ')' if why else ''}: {'ok' if row['ok'] else 'FAIL'}")
        if not row["ok"]:
            bad.append(f"{ROLE[role]} ({role}) mouth {row['mouth']}: {row['to_part_mm']} mm to {who}, "
                       f"{row['to_wall_mm']} mm to the wall, needs {need} mm")
    return out, bad


def fiducials(b):
    """1.0 mm / 2.0 mm-mask fiducials (placement.FIDUCIALS: (x, y) on top, or (x, y, 'B') on the bottom for a board
    with bottom-side assembly): out of the BOM and the CPL."""
    out = []
    for i, f_ in enumerate(PL.FIDUCIALS, 1):
        x, y = f_[0], f_[1]
        side = f_[2] if len(f_) > 2 else "F"
        fp = pcbnew.FootprintLoad(lib_path("Fiducial"), "Fiducial_1mm_Mask2mm")
        fp.SetFPID(pcbnew.LIB_ID("Fiducial", "Fiducial_1mm_Mask2mm"))
        fp.SetReference(f"FID{i}"); fp.SetValue("Fiducial")
        for f in fp.GetFields():                     # JLC silk minimums (the gate checks fields too)
            if f.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                f.SetTextSize(pcbnew.VECTOR2I(MM(SILK_TEXT[0]), MM(SILK_TEXT[0]))); f.SetTextThickness(MM(SILK_TEXT[1]))
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        kx, ky = K(x, y)
        fp.SetPosition(pcbnew.VECTOR2I(MM(kx), MM(ky)))
        b.Add(fp)
        if side == "B":                              # flip once on the board (a free footprint crashes KiCad's flip)
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.BuildCourtyardCaches()
        out.append(fp)
    return out


def jumper_labels(b, fps):
    """Silk labels at the TS source jumper's outer pads: PACK (pad 1, pack lead J2) / BOARD (pad 3, TH1)."""
    fp = fps.get("jp_ts_board")
    if fp is None:
        return
    pb = {p[0]: p[2] for p in pad_boxes(fp)}
    allpads = [bx for f in fps.values() for _, _, bx in pad_boxes(f)] + courtyard_boxes(fp)   # and JP1's own outline
    taken = []
    for pad, lab in (("1", "PACK"), ("3", "BOARD")):
        x0, y0, x1, y1 = pb[pad]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        w, h = 0.75 * len(lab) + 0.2, 1.2                  # 1.0 mm text box
        ax, ay = w / 2 + (x1 - x0) / 2 + 0.3, h / 2 + (y1 - y0) / 2 + 0.3
        cands = [(0, ay), (0, -ay), (ax, 0), (-ax, 0), (ax, ay), (-ax, ay), (ax, -ay), (-ax, -ay)]
        jx0, jy0, jx1, jy1 = courtyard(fp)               # just outside JP1's own outline, level with the pad
        out = [(jx1 + 0.25 + w / 2 - cx, 0), (jx0 - 0.25 - w / 2 - cx, 0)]
        if cx < (jx0 + jx1) / 2:                         # the label goes on its own pad's side
            out.reverse()
        for dx, dy in out + cands + [(1.6 * u, 1.6 * v) for u, v in cands] + [(2.4 * u, 2.4 * v) for u, v in cands]:
            bx = (cx + dx - w / 2, cy + dy - h / 2, cx + dx + w / 2, cy + dy + h / 2)
            if not all(inside_board(px, py, 0.6) for px, py in ((bx[0], bx[1]), (bx[2], bx[3]), (bx[0], bx[3]),
                                                                  (bx[2], bx[1]))):
                continue
            if any(box_gap(bx, p) < 0.2 for p in allpads) or any(box_gap(bx, t) < 0.2 for t in taken):
                continue
            text(b, lab, cx + dx, cy + dy)
            taken.append(bx)
            break
        else:
            print(f"  WARNING: no clear spot for the JP1 '{lab}' label")


LABEL_BAD = []                        # pin_labels: a label the board asks for that found no clear spot


def pin_labels(b, fps):
    """placement.SILK_LABELS = [(role, pad or None, text, side "F" / "B"[, dict(rot=90, rots=(0, 90), size=1.0,
    reach=1.0, optional=True)])] (reach: the furthest the label may sit from the part or pad, mm); "{ref}" and "{n}" in the text stand for the part's reference and its number: a silk label at a connector pin, a test pad or a part, in the nearest clear spot (docs/02 section 90). On the part's
    own side the label goes just outside its courtyard, level with the pin (ink under a body is never seen); on the
    other side of a through-hole part it goes beside the pad. A spot is clear when it is on the board, 0.2 mm from every
    pad and courtyard of that side and from the other silk text, and nearer its own pad than any other labelled pad.
    Returns the labels with no spot: one that is not optional fails the placement checks."""
    labels = list(getattr(PL, "SILK_LABELS", []) or [])
    if not labels:
        return []
    F, Bk = pcbnew.F_Cu, pcbnew.B_Cu
    obst = {"F": [], "B": []}
    for f in fps.values():
        own = "B" if f.IsFlipped() else "F"
        obst[own] += courtyard_boxes(f)
        for p, (_, _, bx) in zip(f.Pads(), pad_boxes(f)):
            for sd, cu in (("F", F), ("B", Bk)):
                if p.IsOnLayer(cu) or p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                    obst[sd].append(bx)
    for d in b.GetDrawings():                                            # the board name and any other silk text
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            bb = d.GetBoundingBox()
            x0, y0 = B(pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetBottom()))
            x1, y1 = B(pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetTop()))
            obst["F" if d.GetLayer() == pcbnew.F_SilkS else "B"].append((x0, y0, x1, y1))

    def target(role, pad):
        f = fps[role]
        if pad is None:
            return courtyard(f)
        return next(bx for n, _, bx in pad_boxes(f) if n == str(pad))

    wanted = {"F": [], "B": []}                                        # every labelled pad, to keep labels unambiguous
    for role, pad, _, side, *_o in labels:
        if role in fps and pad is not None:
            wanted[side].append(target(role, pad))
    taken, bad, n = {"F": [], "B": []}, [], 0
    for role, pad, lab, side, *o in labels:
        o = o[0] if o else {}
        if role not in fps:
            raise SystemExit(f"SILK_LABELS: no part with role {role!r}")
        f = fps[role]
        size, rots = o.get("size", 1.0), o.get("rots", (o.get("rot", 0),))
        lab = lab.format(ref=ROLE[role], n=re.sub(r"\D", "", ROLE[role]))
        t = pcbnew.PCB_TEXT(b)
        t.SetText(lab); t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size))); t.SetTextThickness(MM(max(0.153, size * 0.15)))
        bb = t.GetBoundingBox()
        w0, h0 = pcbnew.ToMM(bb.GetWidth()) + 0.1, pcbnew.ToMM(bb.GetHeight()) + 0.1
        own = target(role, pad)
        cx, cy = (own[0] + own[2]) / 2, (own[1] + own[3]) / 2
        same = ("B" if f.IsFlipped() else "F") == side
        x0, y0, x1, y1 = courtyard(f) if same else own                  # the box the label sits just outside
        cands = []
        for rot in rots:
            w, h = (h0, w0) if rot in (90, 270) else (w0, h0)
            for out in (0.0, 0.5, 1.0, 1.5, 2.0, 3.0):
                for s_ in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6):
                    d = s_ * 0.5
                    g = 0.25 + out
                    cands += [(cx + d, y1 + g + h / 2, w, h, rot), (cx + d, y0 - g - h / 2, w, h, rot),
                              (x1 + g + w / 2, cy + d, w, h, rot), (x0 - g - w / 2, cy + d, w, h, rot)]
        cands.sort(key=lambda c: math.hypot(c[0] - cx, c[1] - cy))
        got = None
        for tx, ty, w, h, rot in cands:
            bx = (tx - w / 2, ty - h / 2, tx + w / 2, ty + h / 2)
            if not all(inside_board(px, py, 0.5) for px, py in ((bx[0], bx[1]), (bx[2], bx[3]), (bx[0], bx[3]), (bx[2], bx[1]))):
                continue
            if any(box_gap(bx, q) < 0.2 for q in obst[side]) or any(box_gap(bx, q) < 0.3 for q in taken[side]):
                continue
            if o.get("reach") is not None and box_gap(bx, (x0, y0, x1, y1)) > o["reach"] + 1e-6:
                continue
            mine = box_gap(bx, own)
            if pad is not None and any(q != own and box_gap(bx, q) < mine + 0.3 for q in wanted[side]):
                continue
            got = (tx, ty, bx, rot)
            break
        if got is None:
            msg = f"{ROLE[role]} ({role}){'.' + str(pad) if pad is not None else ''}: no clear spot for the silk label {lab!r} on side {side}"
            print(("    optional, left off: " if o.get("optional") else "  FAIL silk label ") + msg)
            if not o.get("optional"):
                bad.append(msg)
            continue
        taken[side].append(got[2])
        text(b, lab, got[0], got[1], layer=pcbnew.F_SilkS if side == "F" else pcbnew.B_SilkS, size=size, rot=got[3])
        n += 1
    print(f"silk labels: {n} of {len(labels)} placed, {len(bad)} required label(s) with no spot")
    return bad


def header_labels(b, fps):
    """The 2x20 socket (j_hdr) is unkeyed: a silk arrow and '1' at pin 1, and rail labels (3V3 at pins 1/17, VSYS at
    pins 36/40, each naming its pins), all outside the socket body (list 5 item 4)."""
    fp = fps.get("j_hdr")
    if fp is None:
        return
    pb = {p[0]: p[2] for p in pad_boxes(fp)}
    body = courtyard(fp)
    others = [bx for r, f in fps.items() if f is not fp for _, _, bx in pad_boxes(f)]
    others += [c for r, f in fps.items() if f is not fp for c in courtyard_boxes(f)]
    taken = []

    def spot(pins, lab, size=1.0):
        cx = sum((pb[p][0] + pb[p][2]) / 2 for p in pins) / len(pins)
        cy = sum((pb[p][1] + pb[p][3]) / 2 for p in pins) / len(pins)
        w, h = 0.75 * size * len(lab) + 0.2, 1.2 * size
        x0, y0, x1, y1 = body
        cands = []                                   # just outside each body edge, level with the pins, then slid along
        for s in (0, 1, -1, 2, -2, 3, -3, 4, -4):
            d = s * 1.27
            cands += [(cx + d, y1 + 0.3 + h / 2, "N"), (cx + d, y0 - 0.3 - h / 2, "S"),
                      (x1 + 0.3 + w / 2, cy + d, "E"), (x0 - 0.3 - w / 2, cy + d, "W")]
        cands.sort(key=lambda c: math.hypot(c[0] - cx, c[1] - cy))
        for tx, ty, side in cands:
            bx = (tx - w / 2, ty - h / 2, tx + w / 2, ty + h / 2)
            if not all(inside_board(px, py, 0.6) for px, py in ((bx[0], bx[1]), (bx[2], bx[3]), (bx[0], bx[3]),
                                                                  (bx[2], bx[1]))):
                continue
            if any(box_gap(bx, o) < 0.2 for o in others) or any(box_gap(bx, t) < 0.2 for t in taken):
                continue
            return tx, ty, side, bx
        return None

    # pin 1: '1' and an arrow pointing at the body, both outside it
    s = spot(["1"], "  1")                           # room for the arrow beside the digit
    if s is None:
        print("  WARNING: no clear spot for the J18 pin-1 mark")
    else:
        tx, ty, side, bx = s
        taken.append(bx)
        x0, y0, x1, y1 = body
        dx, dy = {"N": (0, -1), "S": (0, 1), "E": (-1, 0), "W": (1, 0)}[side]   # toward the body
        # digit and arrow side by side across the label box (it is wide, not tall): the arrow on the body side for E/W,
        # on the right for N/S; 0.3 mm between them (they touched when stacked along the arrow)
        sx = -1 if side == "E" else 1
        text(b, "1", tx - sx * 0.6, ty)
        ax, ay = tx + sx * 0.55, ty
        tip = (ax + dx * 0.4, ay + dy * 0.4)
        base = [(ax - dx * 0.4 + dy * 0.4, ay - dy * 0.4 + dx * 0.4), (ax - dx * 0.4 - dy * 0.4, ay - dy * 0.4 - dx * 0.4)]
        poly = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_POLY)
        poly.SetPolyPoints([pcbnew.VECTOR2I(MM(K(*p)[0]), MM(K(*p)[1])) for p in [tip] + base])
        poly.SetLayer(pcbnew.F_SilkS); poly.SetWidth(MM(0.153)); poly.SetFilled(True); b.Add(poly)
    # pins 36/40 are in the row along the board edge, so their label may land across the body from them: name the pins
    for pins, lab in ((["1", "17"], "3V3 1,17"), (["36", "40"], "VSYS 36,40")):
        s = spot(pins, lab)
        if s is None:
            print(f"  WARNING: no clear spot for the J18 '{lab}' label")
            continue
        text(b, lab, s[0], s[1])
        taken.append(s[3])


def addon_outlines(fps):
    """{name: (x0, y0, x1, y1)} for the S/M/L click outlines of each mikroBUS site and the modem-board limit."""
    out = {}
    for site, (ra, rb) in PL.CLICK_SITES.items():
        pa = {p[0]: p[2] for p in pad_boxes(fps[ra])}
        pb = {p[0]: p[2] for p in pad_boxes(fps[rb])}
        xa = (pa["1"][0] + pa["1"][2]) / 2
        xb = (pb["1"][0] + pb["1"][2]) / 2
        y8 = (pa["8"][1] + pa["8"][3]) / 2
        xc = (xa + xb) / 2
        bot = y8 - PL.CLICK_BOTTOM_BELOW_PIN8
        for sz, ln in PL.CLICK_SIZES.items():
            out[f"{site} {sz}"] = (xc - 12.7, bot, xc + 12.7, bot + ln)
    role, w, ln = PL.MODEM_BOARD
    x0, y0, x1, y1 = pads_box(fps[role])
    xc, yc = (x0 + x1) / 2, (y0 + y1) / 2
    out["modem board"] = (xc - w / 2, yc - ln / 2, xc + w / 2, yc + ln / 2)
    return out


def draw_outlines(b, outl):
    """Case inside outline and the add-on outlines on Cmts.User (gate A review layer)."""
    def rect(x0, y0, x1, y1, w=0.12):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
        (ax, ay), (cx, cy) = K(x0, y1), K(x1, y0)
        s.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay))); s.SetEnd(pcbnew.VECTOR2I(MM(cx), MM(cy)))
        s.SetLayer(pcbnew.Cmts_User); s.SetWidth(MM(w)); b.Add(s)
    x0, y0, x1, y1 = PL.CASE_INSIDE
    rect(x0, y0, x1, y1, 0.25)
    text(b, "1554U2GYCL inside (floor)", x0 + 1, y1 - 2, layer=pcbnew.Cmts_User, size=1.5, left=True)
    for name, (a, c, d, e) in outl.items():
        rect(a, c, d, e)
        text(b, name, a + 0.5, e - 1.0, layer=pcbnew.Cmts_User, size=1.0, left=True)


def addon_report(fps, outl):
    """What sits under each add-on outline (parts whose courtyard overlaps it; its own sockets excluded)."""
    own = {r for v in PL.CLICK_SITES.values() for r in v} | {PL.MODEM_BOARD[0]}
    out = {}
    for name, (x0, y0, x1, y1) in outl.items():
        under = []
        for role, fp in fps.items():
            if role in own:
                continue
            if any(a < x1 and x0 < c and bb < y1 and y0 < d for a, bb, c, d in courtyard_boxes(fp)):
                under.append(ROLE[role])
        out[name] = {"outline_mm": [round(v, 2) for v in (x0, y0, x1, y1)], "parts_under": sorted(under, key=_refkey)}
        print(f"under {name:13s} ({x0:.1f},{y0:.1f})-({x1:.1f},{y1:.1f}): {len(under)} parts")
    gap = outl["click 2 S"][0] - outl["click 1 S"][2]
    print(f"gap between the click outlines: {gap:.2f} mm; modem board {outl['modem board']}")
    return out


def _refkey(r):
    m = re.match(r"([A-Z]+)(\d+)", r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


def wall_report(fps):
    """Each part's courtyard-to-wall distance (the nearest of the four inside walls of the case)."""
    x0, y0, x1, y1 = PL.CASE_INSIDE
    rows = []
    for role, fp in fps.items():
        cx0, cy0, cx1, cy1 = courtyard(fp)
        # clip to the board: module courtyards include antenna keep-out space past the edge (U16's runs 15 mm out)
        cx0, cy0, cx1, cy1 = max(cx0, 0.0), max(cy0, 0.0), min(cx1, W), min(cy1, H)
        d = {"left": cx0 - x0, "bottom": cy0 - y0, "right": x1 - cx1, "top": y1 - cy1}
        w = min(d, key=d.get)
        rows.append({"ref": ROLE[role], "role": role, "wall": w, "mm": round(d[w], 1)})
    rows.sort(key=lambda r: r["mm"])
    print("nearest courtyards to the case walls: " + ", ".join(f"{r['ref']} {r['mm']} mm ({r['wall']})" for r in rows[:8]))
    return rows


def ROLE_REF(role):
    return ROLE[role]


def signal_ring_rule():
    """JLC's via note: "Via diameter should be 0.1mm (0.15mm preferred) larger than Via hole size", so a 0.05 mm ring is
    its minimum and 0.075 mm its preferred value, which the .kicad_dru keeps for every via. A board whose owner approved
    a smaller signal via (FINE_VIA_APPROVED, vias.py) whose ring is under 0.075 mm (cs_hive's 0.3 / 0.2 mm, the owner
    2026-11-18: "Allow it (JLC minimum)") gets that ring for its signal vias only: every via of a class that keeps its
    own via in Freerouting (Power, SwitchNode, HighCurrent, the board's POWER_CLASSES) keeps 0.075 mm. The last
    matching rule wins in KiCad's DRC, so this rule follows the general one."""
    if not vias.fine_approved():
        return ""
    vd, vh = vias.signal_via()
    ring = round((vd - vh) / 2, 4)
    if ring >= 0.075 - 1e-9:
        return ""
    if ring < 0.05 - 1e-9:
        raise SystemExit(f"SIGNAL_VIA {(vd, vh)}: a {ring} mm ring is under JLC's 0.05 mm minimum (via diameter 0.1 mm "
                         "larger than its hole)")
    keep = sorted({"Power", "SwitchNode", "HighCurrent"} | set(BC.get("POWER_CLASSES", ())))
    cond = " && ".join(["A.Type == 'Via'"] + [f"!A.hasNetclass('{c}')" for c in keep])
    return (f"(rule \"JLC via annular ring, the approved signal via\" (condition \"{cond}\") "
            f"(constraint annular_width (min {ring:g}mm)))\n")


def jlc_rules():
    """JLCPCB limits as a .kicad_dru (written before any copper is filled; the owner's list 2 item 25). Sources: JLCPCB
    PCB capabilities (6-layer): min track/space 0.09 mm, via hole 0.2 mm (0.15 with FINE_VIA_APPROVED, vias.py), annular
    ring 0.075 mm (JLC's preferred; 0.05 mm, its minimum, for an approved smaller signal via: signal_ring_rule), hole
    to hole 0.5 mm,
    THT hole to inner copper 0.3 mm (a lesson from the first boards), copper to edge 0.3 mm, silkscreen line 0.153 mm, text height
    1.0 mm, silk to pad 0.15 mm."""
    cls = ", ".join(f"{n} {c['rules']['clearance']:g}" for n, c in PL.NETCLASSES.items() if "clearance" in c["rules"])
    dru = f"""(version 1)
# generated by gen_pcb.py jlc_rules() - JLCPCB {COPPER}-layer capabilities (see the function docstring); do not hand-edit
# JLC's 0.09 mm track/space floor is in board setup (min_track_width/min_clearance 0.1 mm), not here: an unconditional
# clearance rule would override this board's net-class clearances ({cls})
""" + house_rules.jlc_lines(vias.floor()[1], signal_ring_rule(), via_gap=density.get("via_gap"),
                              edge=density.get("edge")) + ("# the two pads of one 0201 RF part are 0.18 mm apart: RF50's 0.2 mm is for copper between parts, not inside one"
       + chr(10) if RF_NETS else "") + "".join(
        f"(rule \"RF50 inside {r}\" (condition \"A.memberOfFootprint('{r}') && B.memberOfFootprint('{r}')\") "
        f"(constraint clearance (min 0.15mm)))" + chr(10)
        for r, p_ in sorted(PARTS.items())
        if r[0] in "CLR" and any(NN.bare(n) in RF_NETS for n in p_["pins"].values())) + "".join(
        r + chr(10) for r in getattr(PL, "DRU_EXTRA", [])) + pin_neck_rules()   # board-specific rules (cs_io: barrier)
    open(os.path.join(PRJ, f"{NAME}.kicad_dru"), "w", encoding="utf-8", newline="\n").write(dru)


def pin_neck_rules():
    """placement.PIN_NECK = dict(roles=(...), clearance=mm): at each named fine-pitch part, copper inside its courtyard
    keeps `clearance` from that part's own pads (its pin gap) instead of the net classes' (a neck-down into the pin row;
    cs_satpower 2 oz, 2026-11-09: GND's 0.25 mm class walled in every 0.5 mm-pitch pin beside a GND pin). One line per
    part, named 'pin neck <ref>': power_patch.rules() reads them back for the gate B tools. The voltage spacing rules
    gate B writes come later in the file and still win where they ask more."""
    pn = getattr(PL, "PIN_NECK", None)
    if not pn:
        return ""
    c = float(pn.get("clearance", 0.2))
    out = "# pin necks: copper inside a fine-pitch part's courtyard keeps the part's own pin gap to its pads" + chr(10)
    for role in pn.get("roles", ()):
        r = ROLE[role]
        out += (f"(rule \"pin neck {r}\" (condition \"A.intersectsCourtyard('{r}') && B.memberOfFootprint('{r}')\") "
                f"(constraint clearance (min {c:g}mm)))" + chr(10))
    return out


SILK_MIN_W = 0.153         # JLCPCB minimum silkscreen line width (KiCad's library draws 0.12 mm)
SILK_TEXT = (1.0, 0.153)   # JLCPCB minimum character height and stroke


SILK_PAD_GAP = 0.15        # JLC: silkscreen to pad


def _clip_out(p0, p1, box):
    """t-interval (t0, t1) of segment p0->p1 inside the axis-aligned box (x0, y0, x1, y1), or None (Liang-Barsky)."""
    (x0, y0), (x1, y1) = p0, p1
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, x0 - box[0]), (dx, box[2] - x0), (-dy, y0 - box[1]), (dy, box[3] - y0)):
        if pp == 0:
            if qq < 0:
                return None
            continue
        r = qq / pp
        if pp < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    return t0, t1


def silk_to_jlc(b):
    """JLC silkscreen minimums on every footprint: strokes widened to 0.153 mm; a widened segment that would reach a
    pad of its own footprint is TRIMMED at that pad (cut into the pieces outside the pad + 0.15 mm), so nothing is
    left at the library's 0.12 mm and JLC never clips silk on copper. Pieces shorter than 0.2 mm are dropped.
    Footprint silk text gets a 0.153 mm stroke. Returns (widened, trimmed)."""
    widened = trimmed = 0
    w = SILK_MIN_W
    for fp in b.GetFootprints():
        for f in fp.GetFields():                     # reference/value/user fields on silk (FID1-3 were 0.150 mm)
            if f.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and f.GetTextThickness() < MM(w):
                f.SetTextThickness(MM(w))
        pad1 = next((pd for pd in fp.Pads() if pd.GetNumber() == "1"), None)
        lost_p1 = False
        pads = []
        for pd in fp.Pads():
            bb = pd.GetBoundingBox()
            g_ = MM(SILK_PAD_GAP + w / 2)
            pads.append((bb.GetLeft() - g_, bb.GetTop() - g_, bb.GetRight() + g_, bb.GetBottom() + g_))
        # an outline rectangle that crosses a pad (the PUD headers' NPTH pegs) becomes four segments, so the trim below
        # can cut it at the pad (list 6: two DRC silk-over-copper warnings per board)
        for g in list(fp.GraphicalItems()):
            if (g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and g.GetClass() not in ("PCB_TEXT", "PCB_FIELD")
                    and g.GetShape() == pcbnew.SHAPE_T_RECT and not g.IsAnyFill()):
                cs = list(g.GetRectCorners())
                sides = [((a.x, a.y), (c.x, c.y)) for a, c in zip(cs, cs[1:] + cs[:1])]
                if any(_clip_out(a, c, pb) for a, c in sides for pb in pads):
                    for a, c in sides:
                        s_ = pcbnew.PCB_SHAPE(fp, pcbnew.SHAPE_T_SEGMENT)
                        s_.SetLayer(g.GetLayer()); s_.SetWidth(g.GetWidth())
                        s_.SetStart(pcbnew.VECTOR2I(*a)); s_.SetEnd(pcbnew.VECTOR2I(*c))
                        fp.Add(s_)
                    fp.Remove(g)
        for g in list(fp.GraphicalItems()):
            if g.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                continue
            if g.GetClass() in ("PCB_TEXT", "PCB_FIELD"):
                if g.GetTextThickness() < MM(w):
                    g.SetTextThickness(MM(w))
                continue
            if not hasattr(g, "GetWidth") or g.GetWidth() <= 0 or g.GetWidth() >= MM(w):
                continue                                   # filled shapes (pin-1 marks) and wide strokes stay
            g.SetWidth(MM(w))
            widened += 1
            if g.GetShape() == pcbnew.SHAPE_T_CIRCLE:
                # a ring round a pad (test points): grow it to keep 0.15 mm from the pad plus half the stroke
                for pd in fp.Pads():
                    c, pc = g.GetCenter(), pd.GetPosition()
                    if abs(c.x - pc.x) < MM(0.05) and abs(c.y - pc.y) < MM(0.05):
                        prad = max(pd.GetSize().x, pd.GetSize().y) / 2
                        need = int(prad + MM(SILK_PAD_GAP + w / 2 + 0.01))
                        if g.GetRadius() < need:
                            g.SetRadius(need)
                continue
            if g.GetShape() != pcbnew.SHAPE_T_SEGMENT:
                continue
            p0, p1 = g.GetStart(), g.GetEnd()
            a0, a1 = (p0.x, p0.y), (p1.x, p1.y)
            cuts = sorted(c for c in (_clip_out(a0, a1, pb) for pb in pads) if c)
            if not cuts:
                continue
            keep, t = [], 0.0
            for c0, c1 in cuts:                            # the parts of [0, 1] outside every pad window
                if c0 > t:
                    keep.append((t, c0))
                t = max(t, c1)
            if t < 1.0:
                keep.append((t, 1.0))
            ln = math.hypot(a1[0] - a0[0], a1[1] - a0[1])
            keep = [(u, v) for u, v in keep if (v - u) * ln >= MM(0.2)]
            trimmed += 1
            if pad1 is not None and len(list(fp.Pads())) > 2:
                bb1 = pad1.GetBoundingBox()
                if _clip_out(a0, a1, (bb1.GetLeft() - MM(1.0), bb1.GetTop() - MM(1.0), bb1.GetRight() + MM(1.0),
                                      bb1.GetBottom() + MM(1.0))) and not keep:
                    lost_p1 = True                   # a pin-1 tick next to pad 1 was trimmed away entirely
            pt = lambda u: pcbnew.VECTOR2I(int(a0[0] + (a1[0] - a0[0]) * u), int(a0[1] + (a1[1] - a0[1]) * u))
            if not keep:
                fp.Remove(g)
                continue
            g.SetStart(pt(keep[0][0])); g.SetEnd(pt(keep[0][1]))
            for u, v in keep[1:]:
                n_ = g.Duplicate() if hasattr(g, "Duplicate") else None
                if n_ is None:
                    continue
                n_.SetStart(pt(u)); n_.SetEnd(pt(v))
                fp.Add(n_)
        if lost_p1 and not pin1_marks(fp):            # no pin-1 triangle/dot left: put a dot back outside the trim
            pin1_dot(fp)
    return widened, trimmed


def pin1_dot(fp):
    """A 0.5 mm filled silk dot just outside pad 1, on the side away from the footprint centre and clear of every pad
    (list 4 item 10: the trim had removed J5's pin-1 tick). Returns True when placed."""
    p1 = next((pd for pd in fp.Pads() if pd.GetNumber() == "1"), None)
    if p1 is None:
        return False
    c = fp.GetPosition(); q = p1.GetPosition()
    dx, dy = q.x - c.x, q.y - c.y
    n = math.hypot(dx, dy) or 1.0
    pads = [pd.GetBoundingBox() for pd in fp.Pads()]
    for extra in (0.5, 0.8, 1.2, 1.6):
        r = max(p1.GetSize().x, p1.GetSize().y) / 2 + MM(SILK_PAD_GAP + 0.25 + extra)
        for ux, uy in ((dx / n, dy / n), (dx / n, 0), (0, dy / n), (-dy / n, dx / n)):
            if ux == 0 and uy == 0:
                continue
            m = math.hypot(ux, uy); ux, uy = ux / m, uy / m
            pos = pcbnew.VECTOR2I(int(q.x + ux * r), int(q.y + uy * r))
            box = pcbnew.BOX2I(pcbnew.VECTOR2I(pos.x - MM(0.25 + SILK_PAD_GAP), pos.y - MM(0.25 + SILK_PAD_GAP)),
                               pcbnew.VECTOR2I(MM(0.5 + 2 * SILK_PAD_GAP), MM(0.5 + 2 * SILK_PAD_GAP)))
            if any(box.Intersects(pb) for pb in pads):
                continue
            d = pcbnew.PCB_SHAPE(fp, pcbnew.SHAPE_T_CIRCLE)
            d.SetLayer(pcbnew.F_SilkS); d.SetFilled(True); d.SetWidth(MM(SILK_MIN_W))
            d.SetCenter(pos); d.SetEnd(pcbnew.VECTOR2I(pos.x + MM(0.25), pos.y))
            fp.Add(d)
            return True
    return False


def silk_gate(b):
    """Fail the build on any silkscreen stroke under JLC's 0.153 mm (footprint or board graphics, text strokes) and on
    any visible silk text under JLC's 1.0 mm height (list 5 item 9: cs_io had 0.8 mm labels)."""
    bad = []
    items = [(fp.GetReference(), g) for fp in b.GetFootprints() for g in list(fp.GraphicalItems()) + list(fp.GetFields())]
    items += [("board", d) for d in b.GetDrawings()]
    for owner, g in items:
        if g.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            continue
        if g.GetClass() in ("PCB_TEXT", "PCB_FIELD"):
            if g.IsVisible() and g.GetTextThickness() < MM(SILK_MIN_W) - 1:
                bad.append(f"{owner} text '{g.GetText()}'")
            elif g.IsVisible() and g.GetTextHeight() < MM(SILK_TEXT[0]) - 1:
                bad.append(f"{owner} text '{g.GetText()}' {pcbnew.ToMM(g.GetTextHeight()):.2f} mm high")
        elif hasattr(g, "GetWidth") and 0 < g.GetWidth() < MM(SILK_MIN_W) - 1:
            bad.append(f"{owner} {g.GetShapeStr() if hasattr(g, 'GetShapeStr') else 'shape'}")
    print(f"silk gate: {len(bad)} silkscreen stroke(s) under {SILK_MIN_W} mm or text under {SILK_TEXT[0]} mm"
          + (f": {bad[:8]}" if bad else ""))
    return bad


def pin1_marks(fp):
    """Board-frame boxes of a footprint's silk polygons (KiCad's pin-1 triangles and dots), on its own side's silk."""
    out = []
    for g in fp.GraphicalItems():
        if g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and g.GetClass() != "PCB_TEXT" and g.GetShape() in (pcbnew.SHAPE_T_POLY,
                                                                                              pcbnew.SHAPE_T_CIRCLE):
            bb = g.GetBoundingBox()
            x0, y0 = B(pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetBottom()))
            x1, y1 = B(pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetTop()))
            if (x1 - x0) < 2.0 and (y1 - y0) < 2.0:
                out.append((x0, y0, x1, y1))
    return out


def courtyard(fp):
    cy = fp.GetCourtyard(pcbnew.F_CrtYd if not fp.IsFlipped() else pcbnew.B_CrtYd).BBox()
    if cy.GetWidth() == 0:
        cy = fp.GetBoundingBox(False)
    x0, y0 = B(pcbnew.ToMM(cy.GetLeft()), pcbnew.ToMM(cy.GetBottom()))
    x1, y1 = B(pcbnew.ToMM(cy.GetRight()), pcbnew.ToMM(cy.GetTop()))
    return x0, y0, x1, y1


def inside_board(x, y, m=0.0):
    if not (m <= x <= W - m and m <= y <= H - m):
        return False
    for cx, cy in ((RC, RC), (W - RC, RC), (RC, H - RC), (W - RC, H - RC)):
        if ((x < cx) if cx == RC else (x > cx)) and ((y < cy) if cy == RC else (y > cy)) and math.hypot(x - cx, y - cy) > RC - m:
            return False
    for (x0, y0, x1, y1) in PL.CUTOUTS:
        if x0 - m < x < x1 + m and y0 - m < y < y1 + m:
            return False
    return True


# ---------------------------------------------------------------- outline
def outline(b):
    def seg(a, c):
        if math.hypot(a[0] - c[0], a[1] - c[1]) < 1e-6:
            return                       # a round board (W == H, RCORNER = W / 2): the four arcs meet, no straight
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        (ax, ay), (cx, cy) = K(*a), K(*c)
        s.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay))); s.SetEnd(pcbnew.VECTOR2I(MM(cx), MM(cy)))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); b.Add(s)

    def arc(centre, start, end):
        if RC <= 0:
            return                                     # RCORNER = 0: square corners, the four segments meet
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC)
        (cx, cy), (sx, sy), (ex, ey) = K(*centre), K(*start), K(*end)
        s.SetArcGeometry(pcbnew.VECTOR2I(MM(sx), MM(sy)),
                         pcbnew.VECTOR2I(MM(cx + (((sx - cx) + (ex - cx)) / math.hypot((sx - cx) + (ex - cx), (sy - cy) + (ey - cy))) * RC),
                                         MM(cy + (((sy - cy) + (ey - cy)) / math.hypot((sx - cx) + (ex - cx), (sy - cy) + (ey - cy))) * RC)),
                         pcbnew.VECTOR2I(MM(ex), MM(ey)))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); b.Add(s)
    r = RC
    seg((r, 0), (W - r, 0)); arc((W - r, r), (W - r, 0), (W, r))
    seg((W, r), (W, H - r)); arc((W - r, H - r), (W, H - r), (W - r, H))
    seg((W - r, H), (r, H)); arc((r, H - r), (r, H), (0, H - r))
    seg((0, H - r), (0, r)); arc((r, r), (0, r), (r, 0))


def rect_poly(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def keepout(b, poly, name, layers):
    """Rule area: no tracks, vias, pours (antenna keep-outs) on the given layers."""
    z = pcbnew.ZONE(b)
    ls = pcbnew.LSET()
    for layer in layers:
        ls.AddLayer(layer)
    z.SetLayerSet(ls)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    z.SetZoneName(name)
    o = z.Outline(); o.NewOutline()
    for x, y in poly:
        kx, ky = K(x, y)
        o.Append(MM(kx), MM(ky))
    b.Add(z)


def text(b, s, x, y, layer=pcbnew.F_SilkS, size=1.0, rot=0, left=False):
    t = pcbnew.PCB_TEXT(b)
    if left:
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    kx, ky = K(x, y)
    t.SetText(s); t.SetPosition(pcbnew.VECTOR2I(MM(kx), MM(ky)))
    t.SetLayer(layer); t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    t.SetTextThickness(MM(max(0.153, size * 0.15))); t.SetTextAngle(pcbnew.EDA_ANGLE(rot, pcbnew.DEGREES_T))
    if layer in (pcbnew.B_SilkS, pcbnew.B_Fab):
        t.SetMirrored(True)
    b.Add(t)


def strip_in_pad_vias(fp):
    """Our rule: no via-in-pad. Remove through-hole 'thermal via' pads that sit inside another pad of the footprint."""
    pads = list(fp.Pads())
    smd = [p for p in pads if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    for p in pads:
        if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) and p.GetDrillSize().x < MM(0.5):
            if any(s.HitTest(p.GetPosition()) for s in smd):
                fp.Delete(p)


# ---------------------------------------------------------------- build
def build():
    write_rules()
    comps, padnet = load_netlist()
    path = os.path.join(PRJ, f"{NAME}.kicad_pcb")
    if os.path.exists(path):
        os.remove(path)
    b = pcbnew.NewBoard(path)
    setup_layers(b)
    tb = b.GetTitleBlock()
    tb.SetTitle(BOARD["title"]); tb.SetRevision(BOARD["rev"]); tb.SetDate(BOARD["date"]); tb.SetCompany(BC.get("COMPANY", ""))
    for name in sorted(set(padnet.values())):
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    fps = {}
    missing = []
    for ref, c in comps.items():
        lib, fpname = c["footprint"].split(":")
        fp = pcbnew.FootprintLoad(lib_path(lib), fpname)
        if fp is None:
            missing.append(c["footprint"]); continue
        strip_in_pad_vias(fp)
        # KiCad's stock VQFN-52 cites the nRF54L15 datasheet for its package drawing; U33 is the nRF54LM20A-QGAA-R7
        # (list 7 item 14): say so in the board text
        if hasattr(fp, "GetLibDescription") and "nRF54L15" in fp.GetLibDescription() and PARTS[ref].get("mpn"):
            fp.SetLibDescription(fp.GetLibDescription() + f" - package drawing only; fitted part {PARTS[ref]['mpn']}")
        fp.SetFPID(pcbnew.LIB_ID(lib, fpname))
        fp.SetReference(ref); fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        part = PARTS[ref]
        # Role: placement_diff.py matches boards by role, so a renumbering never hides a move (list 6 item 8)
        for k, v in (("MPN", part.get("mpn", "")), ("LCSC", part.get("lcsc", "")), ("Role", INV[ref])):
            if v:
                f = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k); f.SetText(v); f.SetVisible(False); f.SetLayer(pcbnew.F_Fab)
                fp.Add(f)
        nums = {p.GetNumber() for p in fp.Pads()}
        want = {pin for (r, pin) in padnet if r == ref} | {n for n, net in part["pins"].items()}
        if not want <= nums | {""}:
            print(f"  PIN/PAD MISMATCH {ref} {c['footprint']}: symbol pins without a pad {sorted(want - nums)}")
        for p in fp.Pads():
            key = (ref, p.GetNumber())
            if key in padnet:
                p.SetNet(b.FindNet(padnet[key]))
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(SILK_TEXT[0]), MM(SILK_TEXT[0])))
        fp.Reference().SetTextThickness(MM(SILK_TEXT[1]))
        if part.get("dnp"):
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_DNP | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        if part.get("no_bom") or part.get("hand"):      # not fitted by JLC (pads, test points, the j_modem slot; hand-loaded parts): out of the BOM and the CPL
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        b.Add(fp)
        fps[INV[ref]] = fp
    if missing:
        raise SystemExit(f"footprints not found: {sorted(set(missing))}")
    print("silk to JLC minimums: %d strokes widened, %d segments trimmed at pads" % silk_to_jlc(b))
    import models3d                       # LCSC/EasyEDA bodies for footprints whose KiCad model is missing or none
    models3d.apply(b, BC.NAME + ".3dshapes")
    import jlc_cpl                        # JLC CPL corrections as Fabrication Toolkit fields (FT Rotation/Position Offset)
    jlc_cpl.apply(b, path)

    occupied = []                 # (x0, y0, x1, y1, side, tag) in board coordinates

    def put(role, x, y, rot, side="F"):
        fp = fps[role]
        if (side == "B") != fp.IsFlipped():        # flip onto the requested side (and back again)
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        kx, ky = K(x, y)
        fp.SetPosition(pcbnew.VECTOR2I(MM(kx), MM(ky)))
        fp.SetOrientationDegrees(rot)
        fp.BuildCourtyardCaches()          # KiCad caches courtyards; a moved/flipped footprint keeps the old one otherwise

    def note(role, side, margin=0.2):
        tht = any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fps[role].Pads())
        for x0, y0, x1, y1 in courtyard_boxes(fps[role]):
            occupied.append((x0 - margin, y0 - margin, x1 + margin, y1 + margin, "both" if tht else side, role))
        for x0, y0, x1, y1 in pin1_marks(fps[role]):  # a neighbour's pad must not clip the pin-1 mark (JLC cuts silk)
            occupied.append((x0 - 0.15, y0 - 0.15, x1 + 0.15, y1 + 0.15, side, role + " pin-1 mark"))

    if BC.get("FANOUT_AT_PLACEMENT", False) and BC.get("FANOUT_UNPIN_CAPS", True):
        # a fanned IC's decaps held at a reference spot (PINNED) were packed against its pins; they are placed again
        # after its fan-out, just outside the via rows (hand-placed PLACE caps stay where they are)
        import fanout_ic
        _fan = {INV[f.GetReference()] for f in fanout_ic.fan_parts(b) if f.GetReference() in INV}
        _unpin = [r for r in getattr(PL, "PINNED", {}) if re.match(BC.get("FANOUT_UNPIN", r"(C|Y)\d"), ROLE.get(r, ""))
                  and isinstance(PL.ANCHOR.get(r, (0,))[0], str) and PL.ANCHOR[r][0] in _fan
                  and PL.ANCHOR[r][0] not in BC.get("FANOUT_KEEP_PINNED", ())]
        for r in _unpin:
            PL.PINNED.pop(r)
        print(f"fan-out: {len(_unpin)} pinned parts anchored to fanned ICs placed again after the fan-out")
    for role, v in PL.PLACE.items():
        x, y, rot, side = (v + ("F",))[:4] if len(v) == 3 else v
        put(role, x, y, rot, side)
        note(role, side)
    for role, (x, y, rot, side) in getattr(PL, "PINNED", {}).items():   # auto parts held at a reference spot (list 8)
        put(role, x, y, rot, side)
        note(role, side, 0.1)                                        # the auto-placer's margin, as when it placed them
    for box in PL.KEEPOUT_BOXES:          # areas no auto-placed part may use (antenna, GNSS clearance, RF corridors);
        occupied.append((*box[:4], box[4], box[5], set(box[6]) if len(box) > 6 else set()))   # 7th: roles allowed in
    for f in fiducials(b):              # before the auto-placer, so no part lands on a fiducial's mask opening
        for x0, y0, x1, y1 in courtyard_boxes(f):
            occupied.append((x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2, "B" if f.IsFlipped() else "F", "fiducial"))
    # IC fan-out first (fanout_ic.py, the owner 2026-11-01): each fine-pitch IC's signal pins get their via spots as soon
    # as the IC is placed, and the spots go into the occupied list so no later part lands on them
    fan = None
    if BC.get("FANOUT_AT_PLACEMENT", False):
        import fanout_ic
        fan = fanout_ic.Planner(b, edge=(BX0, BY0, BX0 + W, BY0 + H))
        fan_refs = {f.GetReference() for f in fanout_ic.fan_parts(b)}
        placed_refs = {ROLE[r] for r in list(PL.PLACE) + list(getattr(PL, "PINNED", {})) if r in ROLE}

        # board.FANOUT_ORDER "first" (default): an IC's fan-out is planned as soon as it is placed, before its decaps,
        # which then sit just outside the via rows (their pin-anchor limit grows by FANOUT_CAP_EXTRA, 0.5 mm); "after_caps":
        # the IC's decoupling caps and crystal go first at their pins and the fan-out is planned round them
        # (board.FANOUT_CAPS_FIRST: the roles of the ICs that take "after_caps" on a "first" board)
        own_caps = {}
        for r, spec in PL.ANCHOR.items():
            if isinstance(spec[0], str) and r in fps and re.match(r"(C|Y)\d", ROLE[r]):
                own_caps.setdefault(spec[0], set()).add(r)
        pending, done_roles = [], set(list(PL.PLACE) + list(getattr(PL, "PINNED", {})))

        # board.FANOUT_NUDGE (default: the FANOUT_CAPS_FIRST and FANOUT_KEEP_PINNED ICs, whose fan-out is planned round
        # parts placed before it; "all": every fanned IC): before the IC's fan-out, its small neighbours move straight
        # out of its ideal via rows (fanout_ic.nudge; the owner 2026-11-04: "All ICs can be routed ontop, it might just
        # need some of the supporting components nudged outward"). Hand-placed parts (PLACE) never move.
        _nz = BC.get("FANOUT_NUDGE", None)
        nudge_roles = (set(fps) if _nz == "all" else set(_nz) if _nz is not None else
                       set(BC.get("FANOUT_CAPS_FIRST", ())) | set(BC.get("FANOUT_KEEP_PINNED", ())))
        nudge_parts = BC.get("FANOUT_NUDGE_PARTS", r"(C|R|L|FB|D|TP)\d")

        net_roles = {}                    # net -> roles with a pad on it (a lane lets its own net's parts in)
        for r, f in fps.items():
            for q in f.Pads():
                if q.GetNetname():
                    net_roles.setdefault(NN.bare(q.GetNetname()), set()).add(r)

        def nudge_movable(r):
            return (r in fps and r not in PL.PLACE and re.match(nudge_parts, ROLE[r]) is not None
                    and len(list(fps[r].Pads())) <= fanout_ic.NUDGE["pads"])

        def nudge_fits(fp):
            role = INV[fp.GetReference()]
            side = "B" if fp.IsFlipped() else "F"
            tht = any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads())
            out = []
            for cx0, cy0, cx1, cy1 in courtyard_boxes(fp):
                x0, y0, x1, y1 = cx0 - 0.1, cy0 - 0.1, cx1 + 0.1, cy1 + 0.1
                if not all(inside_board(px, py, 0.4) for px, py in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))):
                    out.append("edge")
                for o in occupied:
                    tag = o[5]
                    if tag in (role, role + " pin-1 mark") or str(tag).endswith((" fan-out", " lane")):
                        continue          # its own boxes; fan-out vias, stubs, lanes: the nudge checks pads against them
                    if not (x0 < o[2] and o[0] < x1 and y0 < o[3] and o[1] < y1):
                        continue
                    if not (o[4] == side or "both" in (o[4], side) or tht):
                        continue
                    if len(o) > 6 and role in o[6]:
                        continue
                    r = str(tag)[:-len(" pin-1 mark")] if str(tag).endswith(" pin-1 mark") else str(tag)
                    out.append(ROLE.get(r, r))
            return sorted(set(out))

        def nudge_move(fp, dx, dy, rot=0):
            role = INV[fp.GetReference()]
            side = "B" if fp.IsFlipped() else "F"
            if dx or dy:
                fp.Move(pcbnew.VECTOR2I(MM(dx), MM(dy)))
            if rot:
                fp.SetOrientationDegrees((fp.GetOrientationDegrees() + rot) % 360)
            fp.BuildCourtyardCaches()
            occupied[:] = [o for o in occupied if o[5] not in (role, role + " pin-1 mark")]
            note(role, side, 0.1)

        def nudge_ok(fp):
            role = INV[fp.GetReference()]
            spec = PL.ANCHOR.get(role)
            if not spec or isinstance(spec[0], (int, float)) or spec[0] not in fps or not re.match(r"(C|Y)\d", ROLE[role]):
                return True
            g = pin_gap(fps, role)
            lim = (spec[2] if len(spec) > 2 else getattr(PL, "PIN_LIMIT", 1.5)) + \
                (BC.get("FANOUT_CAP_EXTRA", 0.5) if spec[0] in FAN_ICS or spec[0] in nudge_roles else 0.0)
            return g is None or g <= lim + 1e-6

        def reserve(role):
            fp = fps[role]
            side = "B" if fp.IsFlipped() else "F"
            if role in nudge_roles:
                near = [fps[r] for r in done_roles if r != role and nudge_movable(r)]
                ring = fanout_ic.ring_parts(fp, near)
                m = fanout_ic.nudge(fan, fp, ring, placed_refs, nudge_fits, nudge_move, NUDGE_LOG, pushable=near,
                                    ok=nudge_ok)
                for ref, (dx, dy, rot) in m.items():
                    NUDGED[INV[ref]] = (dx, -dy, rot)
                print(f"fan-out nudge {ROLE[role]}: {len(m)} small parts moved out of its via rows"
                      + "".join(f"\n  {r} by ({dx:+.2f}, {-dy:+.2f}) mm" + (f", turned {rot}" if rot else "")
                                for r, (dx, dy, rot) in sorted(m.items())))
            # board.FANOUT_CAP_LANES: each decap anchored to this IC keeps a spot in front of its pin, free of vias
            if role in BC.get("FANOUT_CAP_LANES", ()):
                for cr in sorted(own_caps.get(role, ())):
                    ln = fan.lane(fp, PL.ANCHOR[cr][1], fps[cr])
                    if ln:
                        fan.lanes.append(ln)
            for kx0, ky0, kx1, ky1, kind in fan.boxes(fan.fan(fp, placed=placed_refs)):
                (x0, y1), (x1, y0) = B(kx0, ky0), B(kx1, ky1)
                occupied.append((x0, y0, x1, y1, "both" if kind == "both" else side, role + " fan-out"))
            # its top-layer lanes (fanout_ic.exit_lanes: a pin with no via of its own leaves straight out on the top
            # layer, to its decap or anchored part) stay clear of later parts, save parts on the lane's own net; the
            # escape check below judges what is left (the owner 2026-11-04: "All ICs can be routed ontop")
            for kx0, ky0, kx1, ky1, n in fanout_ic.escape_lanes(fan, fp):
                (x0, y1), (x1, y0) = B(kx0, ky0), B(kx1, ky1)
                occupied.append((x0, y0, x1, y1, side, role + " lane", net_roles.get(n, set())))

        caps_first = BC.get("FANOUT_ORDER", "first") == "after_caps"

        def placed_hook(role):
            placed_refs.add(ROLE[role])
            done_roles.add(role)
            if fps[role].GetReference() in fan_refs:
                pending.append(role)
                FAN_ICS.add(role)
            for ic in list(pending):
                if not (caps_first or ic in BC.get("FANOUT_CAPS_FIRST", ())) or own_caps.get(ic, set()) <= done_roles:
                    pending.remove(ic)
                    reserve(ic)
        for role in sorted((r for r in list(PL.PLACE) + list(getattr(PL, "PINNED", {})) if r in fps),
                           key=lambda r: -len(list(fps[r].Pads()))):
            placed_hook(role)
        auto_place(fps, padnet, put, note, occupied, on_placed=placed_hook)
        for ic in pending:                 # caps that never placed: plan the IC's fan-out anyway
            reserve(ic)
    else:
        auto_place(fps, padnet, put, note, occupied)

    if hasattr(PL, "outline"):          # a shaped board (cs_obd: the OBD shell's neck and screw slots) draws its own
        expect = PL.outline(b, K)       # Edge.Cuts and returns the area it should enclose (mm2)
    else:
        outline(b)
        expect = W * H - 4 * (RC ** 2 - math.pi * RC ** 2 / 4) - getattr(PL, "SLOT_AREA", 0.0)   # internal slots (annotate)
    import inspect                      # a board's rule areas may follow placed parts (cs_io: under U6, list 6 item 20)
    for name, poly, layers in (PL.keepouts(fps) if inspect.signature(PL.keepouts).parameters else PL.keepouts()):
        keepout(b, poly, name, layers)
    if fan is not None:                 # the planned fan-out goes on the board (locked, group FANOUT), off any keep-out
        keep = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
        for r in fan.plan:
            if r["ok"] and any(z.Outline().Contains(pcbnew.VECTOR2I(MM(r["via"][0]), MM(r["via"][1]))) for z in keep):
                r["ok"] = False
        nf = fanout_ic.apply(b, fan.plan)
        esc = fanout_ic.escape_check(fan, b, fan.plan)
        fres = fanout_ic.report(fan.plan, os.path.join(PRJ, "gateA"), nudged={ROLE[r]: v for r, v in NUDGED.items()},
                                nudge_log=NUDGE_LOG, escapes=esc)
        for line in NUDGE_LOG:
            print("  NUDGE LEFT", line)
        print(f"fan-out: {nf} of {fres['pins']} IC signal pins fanned, {fres['no_spot']} without a spot"
              + "".join(f"\n  NO FAN-OUT SPOT {d['ref']}: {', '.join(d['no_spot'])}" for d in fres["parts"] if d["no_spot"]))
        c = esc[1]
        print(f"escape check: {c['via']} pins by via, {c['lane']} by a top-layer lane, {c['gnd']} GND to the exposed "
              f"pad, {c['direct']} to a same-net pad beside them; {c['problems']} with no way out"
              + "".join(f"\n  NO ESCAPE {x['ref']}.{x['pin']} {x['net']} at {x['at']}: {x['why']}" for x in esc[0]))
        # a pin with no way out on the top layer fails gate A here, not as a hand-finish item after the route
        ESCAPE_BAD[:] = [f"{x['ref']}.{x['pin']} ({x['net']}) has no way out: {x['why']}" for x in esc[0]]
    PL.annotate(b, text, K)
    jumper_labels(b, fps)
    header_labels(b, fps)
    LABEL_BAD[:] = pin_labels(b, fps)
    group_map(b, fps)
    from silk import place_refs
    place_refs(b)
    stats = report(b, fps, padnet)
    stats["pin_anchor"], pin_bad = pin_check(fps)
    stats["pin_rows"], rows_bad = pin_rows(fps)
    pin_bad = pin_bad + rows_bad
    stats["chain"] = chain_check(fps)
    for (ra, rb), lim in getattr(PL, "PAIRS", {}).items():
        ga = min(box_gap(x, y) for x in courtyard_boxes(fps[ra]) for y in courtyard_boxes(fps[rb]))
        if ga > lim:
            stats["chain"].append(f"{ROLE[ra]} ({ra}) is {ga:.2f} mm from {ROLE[rb]} ({rb}), limit {lim} mm")
            print(f"  FAIL pair {ra}/{rb}: {ga:.2f} mm > {lim} mm")
    stats["keepout"] = keepout_check(fps)
    pin_bad = pin_bad + stats["chain"] + stats["keepout"]
    stats["side_entry"], se_bad = side_entry_report(fps)
    pin_bad = pin_bad + se_bad                     # list 8 item 2: a blocked mouth fails the gate
    stats["escape"] = list(ESCAPE_BAD)             # fanout_ic.escape_check: a pin with no way out fails the gate
    pin_bad = pin_bad + ESCAPE_BAD
    stats["silk_labels"] = list(LABEL_BAD)         # a label the board asks for with no clear spot fails the gate
    pin_bad = pin_bad + LABEL_BAD
    if hasattr(PL, "CLICK_SITES"):                 # core board only: add-on outlines and case walls (cs_io has none)
        outl = addon_outlines(fps)
        draw_outlines(b, outl)
        stats["addon_outlines"] = addon_report(fps, outl)
        for role in getattr(PL, "CLEAR_OF_CLICKS", ()):      # programming pads/buttons reachable with clicks fitted
            under = [n for n, v in stats["addon_outlines"].items() if n.startswith("click") and ROLE[role] in v["parts_under"]]
            if under:
                pin_bad.append(f"{ROLE[role]} ({role}) is under {', '.join(under)}")
                print(f"  FAIL {ROLE[role]} ({role}) is under {', '.join(under)}")
    if hasattr(PL, "CASE_INSIDE"):
        stats["case_walls"] = wall_report(fps)
    ps = pcbnew.SHAPE_POLY_SET()
    ok = b.GetBoardPolygonOutlines(ps, False)
    area = ps.Area() / 1e12
    print(f"outline: ok={ok} outlines={ps.OutlineCount()} area={area:.1f} mm2 (expected {expect:.1f})")
    if not ok or ps.OutlineCount() != 1 or abs(area - expect) > 1.0:
        raise SystemExit("board outline is malformed")
    pcbnew.SaveBoard(path, b)
    txt = open(path, encoding="utf-8").read()
    txt = re.sub(r'\(paper "[^"]*"[^)]*\)', f'(paper "User" {W + 2 * BX0:g} {H + 2 * BY0:g})', txt, count=1)
    import importlib
    stackup = importlib.import_module(getattr(PL, "STACKUP", "stackup"))
    if "(stackup" not in txt:
        txt = txt.replace("\t(setup\n", "\t(setup\n" + stackup.sexpr() + "\n", 1)
    open(path, "w", encoding="utf-8", newline="\n").write(txt)
    json.dump(stats, open(os.path.join(PRJ, "placement_report.json"), "w"), indent=1)
    print("saved", path, "footprints:", len(b.GetFootprints()), "nets:", b.GetNetCount())
    silk_bad = silk_gate(b)
    if stats["overlaps"]:              # list 6 item 7: was printed only (KiCad DRC was the only real gate)
        raise SystemExit(f"courtyard overlap check FAILED: {stats['overlaps']}")
    if pin_bad:
        raise SystemExit(f"placement checks FAILED: {len(pin_bad)} problem(s) (pin anchors, RF chain, pairs, keep-outs, "
                         f"side-entry mouths, fan-out escapes)")
    if silk_bad:
        raise SystemExit(f"silk gate FAILED: {silk_bad[:10]}")


PACK_PARTS = r"(R|C|L|FB|D|TP)\d"        # what pack() may move: small parts with no fan-out or anchors of their own
PACK_STEP = 0.05                       # mm


def pack(fps, put, occupied, auto_side, anchor, free):
    """After the greedy pass: slide each small auto-placed part toward its anchor, 0.05 mm at a time along x then y,
    while its courtyard (with the profile's gap) stays free. The spiral samples spots 0.35 mm apart and takes the first
    that fits, which leaves gaps up to that size round every part; this closes them. A part with a pin-anchor limit was
    placed by the closest-gap search and is left alone, as is anything parts anchor to. Same rotation, same side."""
    targets = {v[0] for v in PL.ANCHOR.values() if isinstance(v[0], str)}
    moved = total = 0
    for _round in range(3):
        any_move = False
        for role, side in auto_side.items():
            if role in targets or not re.match(PACK_PARTS, ROLE[role]):
                continue
            a = anchor(role)
            if a is None:
                continue
            fp = fps[role]
            mine = [o for o in occupied if o[5] == role or o[5] == role + " pin-1 mark"]
            if not mine or any(len(o) > 6 for o in mine):
                continue
            for o in mine:
                occupied.remove(o)
            pos = fp.GetPosition()
            x, y = B(pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y))
            rot = fp.GetOrientationDegrees()
            x0, y0, d0 = x, y, math.hypot(x - a[0], y - a[1])
            tht = any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads())

            def ok(nx, ny):
                put(role, nx, ny, rot, side)
                return all(free((c0 - PART_GAP, c1 - PART_GAP, c2 + PART_GAP, c3 + PART_GAP), "both" if tht else side)
                           for c0, c1, c2, c3 in courtyard_boxes(fp))
            stuck = False
            while not stuck:
                stuck = True
                for ax in (0, 1):
                    delta = (a[0] - x) if ax == 0 else (a[1] - y)
                    if abs(delta) < PACK_STEP:
                        continue
                    st = math.copysign(PACK_STEP, delta)
                    nx, ny = (x + st, y) if ax == 0 else (x, y + st)
                    if ok(nx, ny):
                        x, y, stuck = nx, ny, False
            put(role, x, y, rot, side)
            for cx0, cy0, cx1, cy1 in courtyard_boxes(fp):
                occupied.append((cx0 - PART_GAP, cy0 - PART_GAP, cx1 + PART_GAP, cy1 + PART_GAP, "both" if tht else side, role))
            for cx0, cy0, cx1, cy1 in pin1_marks(fp):
                occupied.append((cx0 - 0.15, cy0 - 0.15, cx1 + 0.15, cy1 + 0.15, side, role + " pin-1 mark"))
            d1 = math.hypot(x - a[0], y - a[1])
            if d0 - d1 > 1e-6:
                moved += 1; total += d0 - d1; any_move = True
        if not any_move:
            break
    print(f"pack: {moved} move(s) of small parts toward their anchors, {total:.1f} mm in all")


def auto_place(fps, padnet, put, note, occupied, on_placed=None):
    """Each part not in PLACE goes next to its anchor pad (placement.ANCHOR, else the pad of a placed part on its most
    specific shared net, preferring its own group's IC), spiral search, rotations 0/90/180/270, inside the board and clear
    of everything placed so far on the same side. Side: placement.SIDE (default F)."""
    placed = set(PL.PLACE) | set(getattr(PL, "PINNED", {}))
    targets = {v[0] for v in PL.ANCHOR.values() if isinstance(v[0], str)}
    todo = [r for r in PL.ORDER() if r not in placed and r in fps]
    by_net = {}
    for (ref, pin), net in padnet.items():
        by_net.setdefault(net, []).append((ref, pin))

    def pad_xy(role, pin):
        for p in fps[role].Pads():
            if p.GetNumber() == pin:
                return B(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
        return None

    def anchor(role):
        if role in PL.ANCHOR:
            a = PL.ANCHOR[role]
            if isinstance(a[0], (int, float)):
                return a
            a, pin = a[0], a[1]
            return pad_xy(a, pin) if a in placed else None
        ref = ROLE[role]
        grp = PARTS[ref]["group"]
        if re.match(r"(U|Q|K|Y|J|SW|F)\d", ref) and grp in PL.GROUP_SEED:
            return PL.GROUP_SEED[grp]
        best = None
        for pad in fps[role].Pads():
            net = padnet.get((ref, pad.GetNumber()))
            if net is None or net == "GND":
                continue
            for oref, opin in by_net.get(net, []):
                orole = INV[oref]
                if oref == ref or orole not in placed:
                    continue
                score = (PARTS[oref]["group"] != grp, len(by_net[net]), oref.startswith(("R", "C", "L", "FB", "TP")))
                if best is None or score < best[0]:
                    best = (score, pad_xy(orole, opin))
        return best[1] if best else None

    def free(box, side):
        x0, y0, x1, y1 = box
        if not all(inside_board(px, py, PLACE_EDGE) for px, py in ((x0, y0), (x1, y0), (x0, y1), (x1, y1), ((x0 + x1) / 2, y0),
                                                            ((x0 + x1) / 2, y1), (x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2))):
            return False
        return not any(x0 < o[2] and o[0] < x1 and y0 < o[3] and o[1] < y1 and (o[4] == side or "both" in (o[4], side))
                       and not (len(o) > 6 and cur[0] in o[6]) for o in occupied)

    def moat(role):
        """The free ring round an IC that other parts anchor to: placement.CAP_RING when the board sets one, else the
        density profile's for the IC's pin pitch (room for a fine-pitch IC's fan-out vias, less for a coarse one)."""
        if hasattr(PL, "CAP_RING"):
            return PL.CAP_RING
        import fanout_ic
        n = sum(1 for p in fps[role].Pads() if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN))
        return density.moat(fanout_ic.pitch(fps[role]) if n >= 5 else None)

    left = list(todo)
    auto_side = {}                            # role -> side, for the parts the plain spiral placed (pack() moves these)
    cur = [None]                              # the role being placed (for keep-outs that let some roles in)
    far = []                                  # roles placed by the second chance, beyond their usual reach
    for phase in (("near", "far") if density.get("pack") else ("near",)):
        if phase == "far" and not left:
            break
        for sweep in range(5):
            progress = False
            for role in list(left):
                cur[0] = role
                _NEAR.clear()
                a = anchor(role)
                if a is None:
                    continue
                first = PL.SIDE.get(role, PL.DEFAULT_SIDE.get(PARTS[ROLE[role]]["group"], "F"))
                fp = fps[role]
                done = False
                # top side within MAX_REACH of the anchor first; failing that the bottom side under the anchor
                reach = PL.MAX_REACH_BIG if re.match(r"(U|Q|K|Y|J|SW|F)\d", ROLE[role]) else PL.MAX_REACH
                if phase == "far":
                    # second chance (house and compact profiles): a part with no spot within its reach takes the
                    # nearest free one anywhere on the board, and is listed for the owner; its pin-anchor limit,
                    # if it has one, is still checked afterwards
                    reach = math.hypot(W, H)
                spec = PL.ANCHOR.get(role)
                if spec and isinstance(spec[0], str) and spec[0] in placed and pin_gap(fps, role) is not None:
                    # pin anchor: of the free spots, the one with the smallest pad-to-pin gap (search until no closer one
                    # can exist)
                    best = None
                    for ring in range(0, int(reach / 0.25)):
                        rr = ring * 0.25
                        if best is not None and rr > best[0] + 2.5:
                            break
                        nk = max(1, int(ring * 6))
                        for k in range(nk):
                            ang = 2 * math.pi * k / nk
                            x, y = a[0] + rr * math.cos(ang), a[1] + rr * math.sin(ang)
                            for rot in (0, 90, 180, 270):
                                put(role, x, y, rot, first)
                                g = pin_gap(fps, role)
                                if best is not None and g >= best[0] - 1e-6:
                                    continue
                                if chain_series(role) and not points_away(fps, role):
                                    continue
                                if rf_chain(role) and (not faces_pad(fps, role) or rf_conflicts(fps, role)):
                                    continue
                                if all(free((cx0 - PART_GAP, cy0 - PART_GAP, cx1 + PART_GAP, cy1 + PART_GAP), first)
                                       for cx0, cy0, cx1, cy1 in courtyard_boxes(fp)):
                                    best = (g, x, y, rot)
                    if best is not None:
                        put(role, best[1], best[2], best[3], first)
                        note(role, first, PART_GAP)
                        placed.add(role); left.remove(role); progress = True
                        if on_placed:
                            on_placed(role)
                        continue
                for side in (first, "B" if first == "F" else "F"):
                    if side == "B" and (role in PL.TOP_ONLY or getattr(PL, "SINGLE_SIDED", False)):
                        continue
                    lim = reach if side == first else max(reach, PL.MAX_REACH_BOTTOM)
                    ring_m = moat(role) if role in targets and re.match(r"(U|Q|K|J)\d", ROLE[role]) else PART_GAP
                    for ring in range(0, int(lim / 0.35)):
                        rr = ring * 0.35
                        nk = max(1, int(ring * 5))
                        for k in range(nk):
                            ang = 2 * math.pi * k / nk
                            x, y = a[0] + rr * math.cos(ang), a[1] + rr * math.sin(ang)
                            for rot in (0, 90, 180, 270):
                                put(role, x, y, rot, side)
                                tht = any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads())
                                if all(free((cx0 - ring_m, cy0 - ring_m, cx1 + ring_m, cy1 + ring_m), "both" if tht else side)
                                       for cx0, cy0, cx1, cy1 in courtyard_boxes(fp)):
                                    done = True
                                    break
                            if done:
                                break
                        if done:
                            break
                    if done:
                        break
                if done and os.environ.get("PLACE_DEBUG") == role:
                    print("DEBUG", role, side, fp.IsFlipped(), courtyard_boxes(fp), [o for o in occupied if o[5] in ("u_comp", "u_led")])
                if done:
                    note(role, side, PART_GAP)
                    auto_side[role] = side
                    if phase == "far":
                        far.append((role, round(math.hypot(x - a[0], y - a[1]), 1)))
                    placed.add(role); left.remove(role); progress = True
                    if on_placed:
                        on_placed(role)
            if not progress:
                break
    if far:
        print(f"second chance: {len(far)} part(s) had no spot within reach and took the nearest free one "
              f"(mm from the anchor): " + ", ".join(f"{r} {d}" for r, d in far))
    if density.get("pack") and not left:
        pack(fps, put, occupied, auto_side, anchor, free)
    for role in left:
        print("  NOT PLACED:", role, ROLE[role], "anchor", anchor(role))
        if os.environ.get("PLACE_TRACE"):
            a = anchor(role)
            if a:
                put(role, a[0] + 3, a[1] + 3, 0, "F")
                for cx0, cy0, cx1, cy1 in courtyard_boxes(fps[role]):
                    print("    box", (cx0, cy0, cx1, cy1), "inside", all(inside_board(px, py, 0.4) for px, py in ((cx0, cy0), (cx1, cy1))),
                          [o for o in occupied if cx0 < o[2] and o[0] < cx1 and cy0 < o[3] and o[1] < cy1][:4])
    print(f"auto-placed {len(todo) - len(left)} of {len(todo)}")


def group_map(b, fps):
    """Outline each functional group's parts on the 'Groups' user layer (gate A colour map stand-in) with its name."""
    groups = {}
    for role, fp in fps.items():
        x0, y0, x1, y1 = courtyard(fp)
        g = PARTS[ROLE[role]]["group"]
        side = "B" if fp.IsFlipped() else "F"
        bx = groups.setdefault((g, side), [1e9, 1e9, -1e9, -1e9])
        bx[0], bx[1], bx[2], bx[3] = min(bx[0], x0), min(bx[1], y0), max(bx[2], x1), max(bx[3], y1)
    for (g, side), (x0, y0, x1, y1) in groups.items():
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
        (ax, ay), (cx, cy) = K(x0, y1), K(x1, y0)
        s.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay))); s.SetEnd(pcbnew.VECTOR2I(MM(cx), MM(cy)))
        s.SetLayer(pcbnew.User_1); s.SetWidth(MM(0.15)); b.Add(s)
        text(b, f"{g}{' (bottom)' if side == 'B' else ''}", x0 + 0.3, y1 - 0.8, layer=pcbnew.User_1, size=0.8, left=True)


def report(b, fps, padnet):
    out = {"overlaps": [], "outside": [], "area_used_top": 0.0, "area_used_bottom": 0.0, "bottom_parts": []}
    boxes = []
    for role, fp in fps.items():
        side = "B" if fp.IsFlipped() else "F"
        tht = any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads())
        for x0, y0, x1, y1 in courtyard_boxes(fp):
            cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
            if cx1 <= cx0 or cy1 <= cy0:
                continue                                   # off-board part of a keep-out (antenna side)
            boxes.append((role, cx0, cy0, cx1, cy1, "both" if tht else side))
            out["area_used_" + ("top" if side == "F" else "bottom")] += (cx1 - cx0) * (cy1 - cy0)
        if side == "B":
            out["bottom_parts"].append(role)
        if not list(fp.Pads()):
            continue                                       # no pads (a silk logo, an imported board's artwork)
        px0, py0, px1, py1 = pads_box(fp)
        if not (inside_board(px0, py0) and inside_board(px1, py1) and inside_board(px0, py1) and inside_board(px1, py0)):
            out["outside"].append(role)
    for i, a in enumerate(boxes):
        for c in boxes[i + 1:]:
            if a[0] != c[0] and (a[5] == c[5] or "both" in (a[5], c[5])) and a[1] < c[3] and c[1] < a[3] and a[2] < c[4] and c[2] < a[4]:
                # no tolerance: KiCad flags any overlap (list 5: a 0.045 mm U16/R82 overlap passed a 0.05 mm allowance)
                if frozenset((a[0], c[0])) not in PL.ALLOWED_OVERLAP:
                    out["overlaps"].append((a[0], c[0]))
    out["overlaps"] = sorted(set(out["overlaps"]))
    board_area = W * H
    print(f"courtyard overlaps: {len(out['overlaps'])} {out['overlaps'][:16]}")
    print(f"parts with pads outside the outline: {out['outside']}")
    print(f"courtyard area: top {out['area_used_top']:.0f} mm2 ({100 * out['area_used_top'] / board_area:.0f} % of the board), "
          f"bottom {out['area_used_bottom']:.0f} mm2 ({len(out['bottom_parts'])} parts)")
    return out


if __name__ == "__main__":
    build()
