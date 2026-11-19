"""Bench test pads (owner request, 2026-09-30): spare pins broken out to small 1.0 mm SMD pads, so other electronics can be wired to
the board and tried over the coming months.

PADS is the single source of truth:
  - design.py makes one test point per row (role, net) and moves the spare pin onto that net;
  - gen_pcb.py pins each pad at its spot (PLACE), hides its reference and draws the short silk label (labels());
  - add() lays the stub / via copper, locked, before fan-out and Freerouting (preroute.hand_routes, like power_copper), so the
    router treats these connections as made and keeps other nets clear of them.

Geometry is KiCad board mm (y down; HAT frame = (x - 10, 94 - y)). The spots come from the 2026-09-30 spare-pin study
(kept in a scratch folder): every pad, stub and via was placed on a copy of run 26 and passed kicad-cli DRC, the via-in-pad gate and a
separate unique-net clearance trial; two pads were nudged after that trial (BL 3V3 east, BL GND west). The Pi header and I2S
pads were added after it (0.75 mm courtyards so two pads fit in each gap beside J4).

What each group gives (see README_revA.md section 5c for firmware notes):
  PI   : Pi GPIO9/11/8/7 (J4 pins 21/23/24/26). Claimed by SPI0 while config.txt has dtparam=spi=on.
  ME   : ME25LS03 (nRF54L15) I2C (P0.03 SCL, P0.02 SDA), SPI (P1.11 SCK, P1.13, P1.14, P1.15), UART (P1.04 TX, P1.05 RX),
         AIN on P1.04/05/11/12/13/14. I/O at +3V3_LR.
  BL   : BL5340PA (nRF5340) I2C (P1.02/P1.03, 1 Mbps pins), SPIM4 (P0.08-P0.12), UART (P1.10/P1.15), AIN5/AIN7 (P0.26/P0.28),
         GPIO P0.16; P0.12 doubles as the I2S MCK for a codec board. On the BOTTOM under the module (RF overhang: reachable
         with the HAT on the Pi). +3V3_H and GND pads beside them.
  I2S  : BL5340PA side of the I2S series resistors R26-R29 (top), for an audio codec board: leave the Pi's I2S disabled, or
         lift R26-R29 to isolate the Pi.
  GNSS : SAM-M10Q EXTINT (time-mark input), bottom, beside GND.
  LED  : last SK6812 DO (drive an external strip), GND and +5V, top right edge.
"""

FP = "mother_hat:TestPoint_Pad_D1.0mm_Tight"
VIA_D, VIA_DRILL = 0.55, 0.3

# (role, silk label, net, side, pad centre, source (role, pad) or None, F.Cu path, via, B.Cu path, track width)
# Paths start inside the source pad and end on the test pad (or on the via); a rail pad without a source is fed by its own
# locked via, placed inside that rail's L5 island.
PADS = [
    # ---- Raspberry Pi header spare GPIOs: straight F.Cu stubs off the through-hole rings (no via: the barrel is on every layer)
    ("tp_pi_gpio9", "IO9", "PI_GPIO9", "F", (44.57, 44.87), ("j_pi", "21"), [(43.77, 42.77), (44.57, 44.87)], None, [], 0.15),
    ("tp_pi_gpio11", "IO11", "PI_GPIO11", "F", (45.61, 46.45), ("j_pi", "23"), [(46.31, 42.77), (45.61, 46.45)], None, [], 0.15),
    ("tp_pi_gpio8", "IO8", "PI_GPIO8", "F", (43.75, 38.13), ("j_pi", "24"), [(46.31, 40.23), (43.75, 38.13)], None, [], 0.15),
    ("tp_pi_gpio7", "IO7", "PI_GPIO7", "F", (45.35, 37.53), ("j_pi", "26"), [(48.85, 40.23), (45.35, 37.53)], None, [], 0.15),
    # ---- ME25LS03 (U11) east castellations -> two staggered columns on top, F.Cu only
    ("tp_me_p0_03", "0.3", "ME_P0_03", "F", (64.15, 22.0), ("u_me", "33"), [(61.95, 20.25), (63.4, 20.25), (64.15, 21.0), (64.15, 22.0)], None, [], 0.15),
    ("tp_me_p0_02", "0.2", "ME_P0_02", "F", (66.35, 23.25), ("u_me", "32"), [(61.95, 21.25), (62.95, 21.25), (63.25, 22.6), (63.9, 23.25), (66.35, 23.25)], None, [], 0.15),
    ("tp_me_p1_12", "1.12", "ME_P1_12", "F", (64.15, 24.5), ("u_me", "30"), [(61.95, 23.25), (63.05, 23.25), (64.15, 24.35), (64.15, 24.5)], None, [], 0.15),
    ("tp_me_p1_11", "1.11", "ME_P1_11", "F", (66.35, 25.75), ("u_me", "28"), [(61.95, 25.25), (63.3, 25.25), (63.8, 25.75), (66.35, 25.75)], None, [], 0.15),
    ("tp_me_p1_13", "1.13", "ME_P1_13", "F", (64.15, 27.0), ("u_me", "27"), [(61.95, 26.25), (63.4, 26.25), (64.15, 27.0)], None, [], 0.15),
    ("tp_me_p1_14", "1.14", "ME_P1_14", "F", (66.35, 28.25), ("u_me", "26"), [(61.95, 27.25), (62.95, 27.25), (63.95, 28.25), (66.35, 28.25)], None, [], 0.15),
    ("tp_me_p1_15", "1.15", "ME_P1_15", "F", (64.15, 29.5), ("u_me", "25"), [(61.95, 28.25), (62.95, 28.25), (64.15, 29.5)], None, [], 0.15),
    ("tp_me_gnd", "G", "GND", "F", (66.35, 30.75), None, [], None, [], 0.15),
    ("tp_me_p1_04", "1.4", "ME_P1_04", "F", (64.15, 32.0), ("u_me", "21"), [(61.95, 32.25), (63.9, 32.25), (64.15, 32.0)], None, [], 0.15),
    ("tp_me_p1_05", "1.5", "ME_P1_05", "F", (66.35, 33.25), ("u_me", "20"), [(61.95, 33.25), (66.35, 33.25)], None, [], 0.15),
    # ---- BL5340PA (U10) outer-ring pads -> F.Cu stub -> tented via -> B.Cu stub -> pad on the BOTTOM under the module
    ("tp_bl_p1_02", "B1.2", "BL_P1_02", "B", (32.6, 35.96), ("u_bl", "37"), [(32.54, 36.2), (32.7, 36.06), (33.22, 36.58)], (33.22, 36.58), [(33.22, 36.58), (32.6, 35.96)], 0.15),
    ("tp_bl_p1_03", "B1.3", "BL_P1_03", "B", (31.06, 37.24), ("u_bl", "38"), [(32.54, 37.0), (31.9, 36.4), (31.74, 36.56)], (31.74, 36.56), [(31.74, 36.56), (31.06, 37.24)], 0.15),
    ("tp_bl_p0_08", "B8", "BL_P0_08", "B", (31.24, 31.74), ("u_bl", "27"), [(32.54, 32.2), (32.28, 31.94), (31.86, 32.36)], (31.86, 32.36), [(31.86, 32.36), (31.24, 31.74)], 0.15),
    ("tp_bl_p0_09", "B9", "BL_P0_09", "B", (34.12, 32.86), ("u_bl", "25"), [(32.54, 31.4), (32.56, 31.38), (33.26, 32.08)], (33.26, 32.08), [(33.26, 32.08), (33.3, 32.04), (34.12, 32.86)], 0.15),
    ("tp_bl_p0_10", "B10", "BL_P0_10", "B", (34.24, 30.86), ("u_bl", "22"), [(32.54, 29.8), (32.56, 29.78), (33.02, 30.24), (33.04, 30.46), (33.24, 30.66)], (33.24, 30.66), [(33.24, 30.66), (33.64, 30.26), (34.24, 30.86)], 0.15),
    ("tp_bl_p0_11", "B11", "BL_P0_11", "B", (32.48, 29.9), ("u_bl", "23"), [(32.54, 30.6), (32.16, 30.24), (31.86, 30.52)], (31.86, 30.52), [(31.86, 30.52), (32.48, 29.9)], 0.15),
    ("tp_bl_p0_12", "B12", "BL_P0_12", "B", (31.4, 26.68), ("u_bl", "20"), [(31.76, 28.86), (31.44, 28.54), (31.42, 28.48), (31.14, 28.18), (32.02, 27.3)], (32.02, 27.3), [(32.02, 27.3), (31.4, 26.68)], 0.15),
    ("tp_bl_p0_16", "B16", "BL_P0_16", "B", (29.98, 28.82), ("u_bl", "17"), [(30.16, 28.86), (30.04, 28.72), (30.58, 28.18)], (30.58, 28.18), [(30.58, 28.18), (29.98, 28.82)], 0.15),
    ("tp_bl_p0_26", "B26", "BL_P0_26", "B", (23.96, 28.9), ("u_bl", "2"), [(23.76, 28.86), (23.24, 29.4), (23.34, 29.52)], (23.34, 29.52), [(23.34, 29.52), (23.96, 28.9)], 0.15),
    ("tp_bl_p0_28", "B28", "BL_P0_28", "B", (25.75, 36.2), ("u_bl", "53"), [(26.14, 37.96), (25.64, 38.5), (25.74, 38.62)], (25.74, 38.62), [(25.74, 38.62), (25.75, 36.2)], 0.15),
    ("tp_bl_p1_10", "B1.10", "BL_P1_10", "B", (23.25, 37.35), ("u_bl", "57"), [(24.56, 37.96), (24.06, 37.42), (24.2, 37.28)], (24.2, 37.28), [(24.2, 37.28), (23.25, 37.35)], 0.15),
    ("tp_bl_p1_15", "B1.15", "BL_P1_15", "B", (28.0, 36.68), ("u_bl", "45"), [(29.36, 37.96), (28.74, 38.64)], (28.74, 38.64), [(28.74, 38.64), (27.4, 37.3), (28.0, 36.68)], 0.15),
    ("tp_bl_3v3a", "3V3", "+3V3_H", "B", (35.19, 34.75), None, [], (34.55, 35.42), [(34.55, 35.42), (35.19, 34.75)], 0.15),
    ("tp_bl_3v3b", "3V3", "+3V3_H", "B", (28.78, 27.2), None, [], (29.555, 27.981), [(29.555, 27.981), (28.78, 27.2)], 0.15),
    ("tp_bl_gnd1", "G", "GND", "B", (28.51, 34.32), None, [], None, [], 0.15),
    ("tp_bl_gnd2", "G", "GND", "B", (32.44, 33.96), None, [], None, [], 0.15),
    ("tp_bl_gnd3", "G", "GND", "B", (28.68, 30.34), None, [], None, [], 0.15),
    # ---- I2S, BL5340PA side of the 33 ohm series resistors (R26-R29, pinned in gen_pcb): audio codec board hook-up, top
    ("tp_i2s_bclk", "BCK", "BL_I2S_BCLK", "F", (37.95, 36.3), ("r_i2s_bclk", "2"), [(39.16, 37.66), (37.95, 36.3)], None, [], 0.15),
    ("tp_i2s_lrck", "LRC", "BL_I2S_LRCK", "F", (62.0, 36.4), ("r_i2s_lrck", "2"), [(62.06, 37.77), (62.0, 36.4)], None, [], 0.15),
    ("tp_i2s_sdout", "SDO", "BL_I2S_SDOUT", "F", (64.85, 36.35), ("r_i2s_din", "2"), [(64.86, 37.74), (64.85, 36.35)], None, [], 0.15),
    ("tp_i2s_sdin", "SDI", "BL_I2S_SDIN", "F", (68.75, 37.7), ("r_i2s_dout", "2"), [(67.4, 37.74), (68.75, 37.7)], None, [], 0.15),
    # ---- SAM-M10Q (U12) EXTINT: via just outside the module at the top board edge, pad on the bottom
    ("tp_gnss_ext", "EXT", "GNSS_EXTINT", "B", (17.4, 11.35), ("u_gnss", "19"), [(18.6, 12.6), (18.6, 11.15)], (18.6, 11.15), [(18.6, 11.15), (17.4, 11.35)], 0.15),
    ("tp_gnss_gnd", "G", "GND", "B", (19.8, 11.35), None, [], None, [], 0.15),
    # ---- last SK6812 (D10) DO along the right board edge; +5V from its own via in the L5 +5V island
    ("tp_led_do", "DO", "LED_DO", "F", (73.85, 51.25), ("led7", "1"), [(73.875, 47.4), (74.58, 47.4), (74.58, 50.4), (73.85, 51.25)], None, [], 0.15),
    ("tp_led_gnd", "G", "GND", "F", (73.9, 53.75), None, [], None, [], 0.15),
    ("tp_led_5v", "5V", "+5V", "F", (74.0, 56.75), None, [(72.9, 57.6), (74.0, 56.75)], (72.9, 57.6), [], 0.3),
]

# design.py: spare pins that move onto a pad net, keyed the way design.py keys them: modules by pin NAME (named()), the GNSS by
# pad number, the LED by name. The pad numbers above are what hat_spec checks, so a name/number mix-up fails verify_spec.
PIN_NETS = {"u_me": {}, "u_bl": {}, "u_gnss": {}, "led7": {}}
for _role, _lab, _net, _side, _xy, _src, *_ in PADS:
    if not _src or _src[0] not in PIN_NETS:
        continue
    if _src[0] in ("u_me", "u_bl"):
        PIN_NETS[_src[0]][_net.split("_", 1)[1].replace("_", ".")] = _net      # ME_P0_03 -> "P0.03"
    elif _src[0] == "led7":
        PIN_NETS["led7"]["DO"] = _net
    else:
        PIN_NETS[_src[0]][_src[1]] = _net
PI_PINS = {src[1]: net for _r, _l, net, _s, _xy, src, *_ in PADS if src and src[0] == "j_pi"}


def hat_place():
    """PLACE entries for gen_pcb (HAT frame, rotation 0)."""
    return {role: (round(x - 10.0, 3), round(94.0 - y, 3), 0, side) for role, _l, _n, side, (x, y), *_ in PADS}


def roles():
    return {row[0] for row in PADS}


# ------------------------------------------------------------------ board geometry (pcbnew only below this line)
def _pad(b, role, num):
    from design import ROLE
    ref = ROLE[role]
    f = next(f for f in b.GetFootprints() if f.GetReference() == ref)
    return next(p for p in f.Pads() if p.GetNumber() == str(num))


def check(b):
    """Fail loudly if a pad or a source pin moved away from the table (the geometry is absolute)."""
    import pcbnew
    from design import ROLE
    bad = []
    for role, _l, net, side, (x, y), src, fpts, via, bpts, _w in PADS:
        fp = next(f for f in b.GetFootprints() if f.GetReference() == ROLE[role])
        px, py = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
        if abs(px - x) > 0.005 or abs(py - y) > 0.005 or fp.IsFlipped() != (side == "B"):
            bad.append(f"{role}: pad at ({px:.3f}, {py:.3f}) {'B' if fp.IsFlipped() else 'F'}, table ({x}, {y}) {side}")
        if src:
            first = (fpts or bpts)[0]
            p = _pad(b, *src)
            if not p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(first[0]), pcbnew.FromMM(first[1]))):
                bad.append(f"{role}: path start {first} is not on {src[0]}.{src[1]}")
    if bad:
        raise SystemExit("test_pads geometry drifted:\n  " + "\n  ".join(bad))


def add(b):
    """Lay the locked stubs and vias. Idempotent (tolerant match, like power_copper)."""
    import pcbnew
    from power_copper import Existing, _net
    MM = pcbnew.FromMM
    check(b)
    have = Existing(b)
    n = 0
    for role, _l, net, side, (x, y), src, fpts, via, bpts, w in PADS:
        ni = _net(b, net)
        assert ni is not None, net
        for layer, pts in ((pcbnew.F_Cu, fpts), (pcbnew.B_Cu, bpts)):
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if (abs(x0 - x1) < 1e-6 and abs(y0 - y1) < 1e-6) or have.has_seg(net, layer, (x0, y0), (x1, y1)):
                    continue
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
                t.SetWidth(MM(w)); t.SetNet(ni); t.SetLayer(layer); t.SetLocked(True)
                b.Add(t); have.add_seg(net, layer, (x0, y0), (x1, y1)); n += 1
        if via and not have.has_via(net, *via):
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(MM(via[0]), MM(via[1]))); v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL))
            v.SetNet(ni); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetLocked(True)
            b.Add(v); have.add_via(net, *via); n += 1
    print(f"test pads: {len(PADS)} pads ({n} stub/via items added)")
    return n


def placer_boxes(to_hat, margin=0.3):
    """Top-side stubs and all vias as HAT-frame boxes, so the auto-placer keeps parts off them."""
    boxes = []
    for role, _l, net, side, xy, src, fpts, via, bpts, w in PADS:
        m = w / 2 + margin
        for (x0, y0), (x1, y1) in zip(fpts, fpts[1:]):
            (ax, ay), (bx, by) = to_hat(min(x0, x1) - m, max(y0, y1) + m), to_hat(max(x0, x1) + m, min(y0, y1) - m)
            boxes.append((ax, ay, bx, by))
        if via:
            m = VIA_D / 2 + margin
            (ax, ay), (bx, by) = to_hat(via[0] - m, via[1] + m), to_hat(via[0] + m, via[1] - m)
            boxes.append((ax, ay, bx, by))
    return boxes


LABEL_GROUP = "test_pad_labels"
MIN_MARGIN = 0.3          # a label must be this much nearer its own pad centre than any other test pad or J4 pin


def labels(b, avoid_refs=False):
    """0.8 mm silk label for each pad (mirrored on the bottom), kept in the PCB group 'test_pad_labels' so finish.py can redraw it.

    A label must be unambiguous: it goes where it is at least MIN_MARGIN nearer its own pad than any other test pad or header
    pin (the best such spot clear of pads, silk and other labels wins). The ME25LS03 pads are staggered in two columns 1.25 mm
    apart, where no spot beside a pad passes that test, so their labels form one column right of the pads, each level with
    its pad, and the inner column gets a thin silk leader through the gap to its label. avoid_refs: also keep clear of the
    reference designators (set when redrawing on a board whose references are already placed)."""
    import math
    import pcbnew
    from design import ROLE
    MM, TO = pcbnew.FromMM, pcbnew.ToMM
    H, TH, WCH = 0.8, 0.12, 0.65

    def box(bb, g=0.0):
        return (TO(bb.GetLeft()) - g, TO(bb.GetTop()) - g, TO(bb.GetRight()) + g, TO(bb.GetBottom()) + g)

    def hit(a, c):
        return not (a[2] <= c[0] or c[2] <= a[0] or a[3] <= c[1] or c[3] <= a[1])

    def bdist(bb, px, py):
        return math.hypot(max(bb[0] - px, 0, px - bb[2]), max(bb[1] - py, 0, py - bb[3]))

    # ---- remove what a previous pass drew (grouped), and ungrouped labels from before the group existed
    for g in list(b.Groups()):
        if g.GetName() == LABEL_GROUP:
            for it in list(g.GetItems()):
                b.Delete(it)
            b.Remove(g)
    texts = {(row[1], row[4]) for row in PADS}
    for d in list(b.GetDrawings()):
        if d.GetClass() == "PCB_TEXT" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            p = d.GetPosition()
            if any(d.GetText() == lab and math.hypot(TO(p.x) - x, TO(p.y) - y) < 4.0 for lab, (x, y) in texts):
                b.Delete(d)
    grp = pcbnew.PCB_GROUP(b)
    grp.SetName(LABEL_GROUP)
    b.Add(grp)

    edge = box(b.GetBoardEdgesBoundingBox(), -0.3)
    own_refs = {ROLE[r] for r in roles()}
    placed, missing, weak = [], [], []
    for side, cu, silk in (("F", pcbnew.F_Cu, pcbnew.F_SilkS), ("B", pcbnew.B_Cu, pcbnew.B_SilkS)):
        obst = [box(p.GetBoundingBox(), 0.12) for fp in b.GetFootprints() for p in fp.Pads() if p.IsOnLayer(cu)]
        for fp in b.GetFootprints():
            if fp.GetReference() in own_refs:          # the pads' own rings: exact squares below, not bounding box + margin
                continue
            for g in fp.GraphicalItems():
                if g.GetLayer() == silk:
                    obst.append(box(g.GetBoundingBox(), 0.05))
            if avoid_refs:
                for t in (fp.Reference(), fp.Value()):
                    if t.IsVisible() and t.GetLayer() == silk:
                        obst.append(box(t.GetBoundingBox(), 0.05))
        for d in b.GetDrawings():
            if d.GetLayer() == silk:
                obst.append(box(d.GetBoundingBox(), 0.05))
        mine = [row[4] for row in PADS if row[3] == side]
        obst += [(x - 0.76, y - 0.76, x + 0.76, y + 0.76) for (x, y) in mine]      # ring r 0.7 + half its 0.12 stroke
        # pads a reader could confuse a label with: every test pad on this side (the big J4 header rings are not mistaken for them),
        # with the net, because some mix-ups cost more than others: two different rails (5V taken for GND shorts the Pi's 5 V)
        # must be far apart, a rail next to a signal less so, two signals least
        others = [(TO(p.GetPosition().x), TO(p.GetPosition().y), p.GetNetname().lstrip("/")) for fp in b.GetFootprints()
                  if fp.GetReference().startswith("TP") and fp.IsFlipped() == (side == "B") for p in fp.Pads()]
        RAILS = {"GND", "+3V3_H", "+5V", "+3V3_PI", "+3V3_BL", "+3V3_LR", "SYS", "BAT", "VIN_EF"}

        def penalty(net_a, net_b):
            if net_a == net_b:
                return 0.0
            ra, rb = net_a in RAILS, net_b in RAILS
            return 1.0 if (ra and rb) else 0.3 if (ra or rb) else 0.0
        rows = [row for row in PADS if row[3] == side]
        me_col = max((row[4][0] for row in rows if row[0].startswith("tp_me_")), default=None)

        def n_free(row):                  # how many spots are clear of the fixed obstacles: the tightest labels go first
            x, y = row[4]
            n = 0
            for r in (0.0, 0.35, 0.9):
                for cx, cy in ((x + 1.8 + r, y), (x - 1.8 - r, y), (x, y - 1.3 - r), (x, y + 1.3 + r)):
                    bb = (cx - 0.9, cy - 0.47, cx + 0.9, cy + 0.47)
                    n += not any(hit(bb, o) for o in obst)
            return n
        rows.sort(key=lambda row: (not row[0].startswith("tp_me_"), n_free(row)))
        for role, lab, net, s, (x, y), *_ in rows:
            t = pcbnew.PCB_TEXT(b)            # measure the real text box: "1.12" is much narrower than 4 x 0.65 mm
            t.SetText(lab); t.SetLayer(silk)
            t.SetTextSize(pcbnew.VECTOR2I(MM(WCH), MM(H))); t.SetTextThickness(MM(TH))
            if side == "B":
                t.SetMirrored(True)
            t.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
            tb = box(t.GetBoundingBox())
            w, hh = tb[2] - tb[0], H + TH + 0.02
            near = [(ox, oy, penalty(net, on)) for ox, oy, on in others if math.hypot(ox - x, oy - y) > 0.05]
            spot, leader = None, None
            if role.startswith("tp_me_"):
                cx = me_col + 0.82 + w / 2
                bb = (cx - w / 2, y - hh / 2, cx + w / 2, y + hh / 2)
                if not (any(hit(bb, o) for o in obst) or any(hit(bb, o) for o in placed)) and bb[2] <= edge[2]:
                    spot = (cx, y, bb, 1.0)
                    if x < me_col - 0.1:                                       # inner column: leader through the gap
                        leader = ((x + 0.85, y), (bb[0] - 0.12, y))
            if spot is None:
                best = None
                for k, r in enumerate((0.0, 0.15, 0.35, 0.6, 0.9, 1.2)):
                    for cx, cy in ((x + 0.82 + w / 2 + r, y), (x - 0.82 - w / 2 - r, y), (x, y - 0.8 - hh / 2 - r), (x, y + 0.8 + hh / 2 + r),
                                   (x - 0.4, y - 0.8 - hh / 2 - r), (x + 0.4, y - 0.8 - hh / 2 - r),     # above / below, slid sideways
                                   (x - 0.4, y + 0.8 + hh / 2 + r), (x + 0.4, y + 0.8 + hh / 2 + r),
                                   (x + 0.6 + w / 2 + r, y - 0.95), (x - 0.6 - w / 2 - r, y - 0.95),
                                   (x + 0.6 + w / 2 + r, y + 0.95), (x - 0.6 - w / 2 - r, y + 0.95)):
                        bb = (cx - w / 2, cy - hh / 2, cx + w / 2, cy + hh / 2)
                        if bb[0] < edge[0] or bb[1] < edge[1] or bb[2] > edge[2] or bb[3] > edge[3]:
                            continue
                        if any(hit(bb, o) for o in obst) or any(hit(bb, o) for o in placed):
                            continue
                        margin = min((bdist(bb, ox, oy) - pen for ox, oy, pen in near), default=9) - bdist(bb, x, y)
                        score = margin - 0.05 * k                  # prefer the closer rings when margins are alike
                        if best is None or score > best[3]:
                            best = (cx, cy, bb, score, margin)
                if best:
                    spot = best[:4]
                    if best[4] < MIN_MARGIN:
                        weak.append(f"{role} '{lab}' ({best[4]:.2f} mm)")
            if spot is None:
                missing.append(f"{role} '{lab}'")
                continue
            t.SetPosition(pcbnew.VECTOR2I(MM(spot[0]), MM(spot[1])))
            b.Add(t); grp.AddItem(t)
            placed.append(spot[2])
            if leader:
                ln = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
                ln.SetStart(pcbnew.VECTOR2I(MM(leader[0][0]), MM(leader[0][1])))
                ln.SetEnd(pcbnew.VECTOR2I(MM(leader[1][0]), MM(leader[1][1])))
                ln.SetLayer(silk); ln.SetWidth(MM(0.1))
                b.Add(ln); grp.AddItem(ln)
    print(f"test pad labels: {len(placed)} placed"
          + (f", no room for {missing}" if missing else "")
          + (f", below the {MIN_MARGIN} mm margin: {weak}" if weak else ""))
    return missing, weak
