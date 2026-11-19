"""L5 power islands: compact rectangular islands under the parts a rail feeds, GND everywhere else on the layer.

Round-4 redesign (2026-09-29, owner's review: "they normally look more square"). The first version grew one region per rail from its
pads along the spanning tree between them. That gave irregular, stair-stepped regions with narrow necks, rail copper at the board edge,
a void where a removed fill island left neither rail nor GND, and many split boundaries for L3/L4 signals to cross.

The heavy currents now run in locked copper (power_copper.py, battery_path.py), so L5 no longer carries rails across the board. It only
gives each cluster of small loads a local plane (decoupling area against L6 GND 0.1 mm below, and a landing for fan-out vias):

- An island is the bounding rectangle of the pads (on the island's net) of the parts listed for it, plus MARGIN. A spec may add a
  "leg" to reach the rail's locked link vias nearby, and several specs of one net merge where they touch.
- Islands earlier in ISLANDS win overlaps. Later islands of other nets lose the overlap plus CLEAR, so boundaries stay straight.
- Every island stays FRAME mm inside the board outline, so L5 has a continuous GND frame at the edge. The ME25LS03 antenna keep-outs
  are cut out. Corners are chamfered at 45 degrees.
- Rails without an island (+12V_RAW, +12V_F, VIN_D, BAT, BATP_CONN) have their own locked trunks. Their L5 area is GND.

Zones are named "L5_split:<net>" (region_outlines, plane_map and finish rely on it) with unique priorities above the GND background.
"""
import pcbnew

MM, TO = pcbnew.FromMM, pcbnew.ToMM
LAYER = pcbnew.In4_Cu
ZONE_TAG = "L5_split"
MARGIN = 0.8        # mm around the pads that define an island
CLEAR = 0.35        # mm kept between islands of different nets (the zone clearance is 0.25)
FRAME = 1.6         # mm of GND between any island and the board edge: the edge via fence (1 mm in) lands in L5 GND with 0.3 mm to spare,
                    # and the GNSS supply pads on the module's edge row still get fan-out vias into the +3V3_H island
CHAMFER = 1.0       # mm, 45-degree corners
LEG_REACH = 8.0     # mm: the rail's locked link vias this close to an island get a leg to it
MIN_AREA = 4.0      # mm2

LED_CAPS = [f"c_led{n}" for n in range(7)]          # c_led7 sits by itself near the top-right corner: routed, no island
ISLANDS = [          # (net, name, roles whose pads on this net define the rectangle, legs to the rail's link vias)
    # R5 and R38 (AVCC, OVPSET) take VIN_EF by a trace: listed here they stretched this island over the SYS one, which loses overlaps
    ("VIN_EF", "eFuse output / charger input", ["u_efuse", "c_ef_out1", "d_tvs2", "q_ac", "c_acgd"], False),
    ("SYS", "power path to buck input", ["r_ac", "u_chg", "c_pvcc1", "c_pvcc2", "c_pvcc_hf", "q_bat", "c_sys1", "c_sys2",
                                          "c_sys_hf", "c_bin1", "c_bin2", "c_bhf1", "c_bhf2", "u_buck"], False),   # one island (L5 review F3)
    ("+5V", "ORing FET / header 5 V pins", ["q_or", "c_5v1", "c_5v2", "c_5v_hf", "u_orr", "j_pi"], False),
    ("+5V", "3V3 buck input + LED row", ["u_3v3", "c_3in"] + [f"led{n}" for n in range(8)] + LED_CAPS, False),
    ("+5V", "LED buffer and bulk", ["u_led", "c_led_buf", "c_led_bulk1", "c_led_bulk2", "c_led5"], False),
    ("+3V3_H", "radio overhang", ["u_gnss", "c_gn1", "c_gn2", "c_gn3", "c_gn4", "fb_bl", "fb_me", "j_bl_swd", "j_me_swd",
                                  "r_pps_pu"], True),
]
# Courtyards (+0.5 mm) cut out of an island. The lightning sensor and its ferrite-rod coil sit over GND on every layer (the AS3935
# draws ~70 uA and is routed). The GNSS keeps +3V3_H under it: its supply pins face the board edge and its caps cannot sit near
# them, so the plane (0.1 mm over L6 GND) is its low-inductance decoupling path; L2 is solid GND under the module (L5 review EMC-1).
EXCLUDE = {"radio overhang": ["u_as", "l_ant", "c_ant", "r_ant", "c_as_bat", "c_as_acg", "c_as_reg"]}
WIDE = {"radio overhang": 2.0}     # wider margin: the GNSS supply pads sit on the module's outer row and fan out away from it


def _rect_ps(x0, y0, x1, y1, to_kicad):
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        kx, ky = to_kicad(x, y)
        ps.Append(MM(kx), MM(ky))
    return ps


def _poly_ps(pts, to_kicad):
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for x, y in pts:
        kx, ky = to_kicad(x, y)
        ps.Append(MM(kx), MM(ky))
    return ps


def _pads_box(b, ROLE, net, roles, to_hat):
    boxes = []
    refs = {ROLE[r] for r in roles if r in ROLE}
    for fp in b.GetFootprints():
        if fp.GetReference() not in refs:
            continue
        for p in fp.Pads():
            if p.GetNetname() != net:
                continue
            bb = p.GetBoundingBox()
            (x0, y1), (x1, y0) = to_hat(TO(bb.GetLeft()), TO(bb.GetTop())), to_hat(TO(bb.GetRight()), TO(bb.GetBottom()))
            boxes.append((x0, y0, x1, y1))
    if not boxes:
        return None
    return (min(q[0] for q in boxes), min(q[1] for q in boxes), max(q[2] for q in boxes), max(q[3] for q in boxes))


def _legs(b, net, box, to_hat):
    """Rectangles from the island to the rail's locked link vias (power_copper) within LEG_REACH of it."""
    import power_copper
    x0, y0, x1, y1 = box
    pts = []
    for n, kx, ky in power_copper.geometry(b).vias:
        if n.lstrip("/") != net.lstrip("/"):
            continue
        x, y = to_hat(kx, ky)
        inside = x0 <= x <= x1 and y0 <= y <= y1
        dx, dy = max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)
        if not inside and (dx * dx + dy * dy) ** 0.5 <= LEG_REACH:
            pts.append((x, y))
    if not pts:
        return []
    lx0, ly0 = min(p[0] for p in pts) - MARGIN, min(p[1] for p in pts) - MARGIN
    lx1, ly1 = max(p[0] for p in pts) + MARGIN, max(p[1] for p in pts) + MARGIN
    # bridge straight across to the island along the axis on which the leg and the island overlap
    if lx1 > x0 and lx0 < x1:
        return [(lx0, min(ly0, y1), lx1, max(ly1, y0))]
    return [(min(lx0, x1), ly0, max(lx1, x0), ly1)]


def build(b, inside_hat, to_hat, keepouts_hat=(), to_kicad=None, board_outline=None):
    """Create the L5 islands. to_hat(kx, ky) -> HAT, to_kicad(x, y) -> KiCad; board_outline(0) -> HAT polygon of the outline.
    keepouts_hat: HAT rectangles with no L5 copper (antenna keep-outs). Returns [(net, name, area_mm2, priority)]."""
    from design import ROLE
    frame = _poly_ps(board_outline(0.0), to_kicad)        # the board outline, notches included, shrunk by FRAME
    frame.Inflate(-MM(FRAME), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.005))
    cut = pcbnew.SHAPE_POLY_SET()
    for k in keepouts_hat:
        cut.BooleanAdd(_rect_ps(*k, to_kicad))
    placed = []                                     # (net, SHAPE_POLY_SET) in priority order
    made = []
    for net, name, roles, legs in ISLANDS:
        box = _pads_box(b, ROLE, net, roles, to_hat)
        if box is None:
            print(f"  L5 island {name}: no {net} pads on its parts, skipped")
            continue
        m = WIDE.get(name, MARGIN)
        box = (box[0] - m, box[1] - m, box[2] + m, box[3] + m)
        ps = _rect_ps(*box, to_kicad)
        for leg in (_legs(b, net, box, to_hat) if legs else []):
            ps.BooleanAdd(_rect_ps(*leg, to_kicad))
        boxes = []                                  # one rectangular window round all excluded parts' courtyards
        for role in EXCLUDE.get(name, []):
            fp = next((f for f in b.GetFootprints() if f.GetReference() == ROLE.get(role)), None)
            if fp is not None:
                cy = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
                if cy.GetWidth() == 0:
                    cy = fp.GetBoundingBox(False, False)
                (ex0, ey1), (ex1, ey0) = to_hat(TO(cy.GetLeft()), TO(cy.GetTop())), to_hat(TO(cy.GetRight()), TO(cy.GetBottom()))
                boxes.append((ex0, ey0, ex1, ey1))
        if boxes:
            win = _rect_ps(min(q[0] for q in boxes) - 0.5, min(q[1] for q in boxes) - 0.5,
                           max(q[2] for q in boxes) + 0.5, max(q[3] for q in boxes) + 0.5, to_kicad)
            ps.BooleanSubtract(win.Chamfer(MM(CHAMFER)))
        ps.BooleanIntersection(frame)
        if cut.OutlineCount():
            ps.BooleanSubtract(cut)
        for onet, ops in placed:                    # earlier islands of other nets win the overlap, plus CLEAR
            if onet != net:
                grown = pcbnew.SHAPE_POLY_SET(ops)
                grown.Inflate(MM(CLEAR), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.005))
                ps.BooleanSubtract(grown)
        ps = ps.Chamfer(MM(CHAMFER))
        ps.Simplify()
        placed.append((net, ps))
        made.append((net, name, ps))
    # merge same-net islands (touching ones become one outline), then one zone per outline, smallest first = highest priority
    merged, names = {}, {}
    for net, name, ps in made:
        if net in merged:
            merged[net].BooleanAdd(ps)
        else:
            merged[net] = pcbnew.SHAPE_POLY_SET(ps)
        names.setdefault(net, []).append(name)
    zones = []
    for net, ps in merged.items():
        ps.Simplify()
        name = " + ".join(names[net])
        for k in range(ps.OutlineCount()):
            one = pcbnew.SHAPE_POLY_SET()
            one.AddOutline(ps.Outline(k))
            for h in range(ps.HoleCount(k)):       # keep cut-outs (the lightning sensor's GND window) as holes
                one.AddHole(ps.Hole(k, h))
            area = one.Area() / 1e12
            if area >= MIN_AREA:
                zones.append((area, net, name, one))
    zones.sort(key=lambda t: t[0])
    out = []
    prio = len(zones) + 1
    for area, net, name, one in zones:
        z = pcbnew.ZONE(b)
        z.SetLayer(LAYER)
        z.SetNet(b.FindNet(net))
        z.SetZoneName(f"{ZONE_TAG}:{net}")
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(MM(0.25)); z.SetMinThickness(MM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline()                              # copy into the zone's own polygon (SetOutline would take ownership of a
        o.AddOutline(one.Outline(0))                  # Python-owned set and crash the save)
        for h in range(one.HoleCount(0)):
            o.AddHole(one.Hole(0, h))
        b.Add(z)
        out.append((net, name, round(area, 1), prio))
        prio -= 1
    summary = {}
    for net, name, area, _ in out:
        summary.setdefault(net, []).append(area)
    print("L5 islands:", {n: f"{len(a)} x, {sum(a):.0f} mm2" for n, a in summary.items()})
    return out


def region_outlines(b):
    """{net: [SHAPE_POLY_SET outline]} of the L5 islands (for the fan-out via check)."""
    out = {}
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetLayer() != LAYER or not z.GetZoneName().startswith(ZONE_TAG):
            continue
        out.setdefault(z.GetNetname(), []).append(z.Outline())
    return out
