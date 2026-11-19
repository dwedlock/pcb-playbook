"""Deliberate power copper: wide locked trunks and via clusters for every high-current path, laid BEFORE autorouting.

Why: Freerouting routes power nets with the net-class width (0.3 mm) and the DRC repair closes what is left with 0.2 mm
tracks, so 'DRC clean' boards carried 4-6 A through single vias and 0.2 mm inner tracks (round-2 power review). Here each
path is drawn from the placed pads: short stubs off fine-pitch pins onto a wide bar, wide trunks between power pads, and via
clusters where a path changes layer. The items are locked; KiCad exports them to the DSN as fixed wires, so Freerouting keeps
other nets out of them and treats the connections as already made (it only routes the small branches of these nets).
power_check.py then gates the routed board on DC resistance and via current.

Coordinates are KiCad mm (y down). Stage functions (STAGES) read pad positions through the Ctx helper, so small placement
changes move the copper with the parts. gen_pcb calls placer_boxes() so auto-placed parts stay off the trunks; route.py/preroute
call add() before fan-out and routing.
"""
import math

import pcbnew

MM, TO = pcbnew.FromMM, pcbnew.ToMM
VIA_D, VIA_DRILL = 0.55, 0.3
LAYER = {"F": pcbnew.F_Cu, "L3": pcbnew.In2_Cu, "L4": pcbnew.In3_Cu, "B": pcbnew.B_Cu}   # L5 = split planes, L2 = GND
NOTCH_X = 45.0       # camera notch left edge (HAT x; gen_pcb.NOTCH_CAM), open below y 18
HEAT = (28.2, 16.8, 39.2, 28.8)   # bottom heat pad over the Pi 5 SoC (HAT frame; gen_pcb.HEAT): vias stay 0.4 mm out of it


class Ctx:
    """Pad lookup by design role plus the lists the stages fill."""

    def __init__(self, b):
        from design import ROLE
        self.b = b
        self.fp = {role: next((f for f in b.GetFootprints() if f.GetReference() == ref), None) for role, ref in ROLE.items()}
        self.tracks = []        # (net, width, layer key, [(x, y), ...])
        self.vias = []          # (net, x, y)

    def pad(self, role, num):
        f = self.fp[role]
        for p in f.Pads():
            if p.GetNumber() == str(num):
                return p
        raise KeyError(f"{role}.{num}")

    def c(self, role, num):
        """Centre of the pad's bounding box (custom pads report their anchor as the position)."""
        bb = self.pad(role, num).GetBoundingBox()
        return TO(bb.GetCenter().x), TO(bb.GetCenter().y)

    def bb(self, role, num):
        bb = self.pad(role, num).GetBoundingBox()
        return TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())

    def net(self, role, num):
        return self.pad(role, num).GetNetname()

    # ---- HAT-frame helpers (x right, y UP, origin lower-left; KiCad = (x + 10, 94 - y))
    @staticmethod
    def k(x, y):
        return x + 10.0, 94.0 - y

    def ch(self, role, num):
        """Pad centre in the HAT frame."""
        x, y = self.c(role, num)
        return x - 10.0, 94.0 - y

    def bh(self, role, num):
        """Pad box in the HAT frame: (left, bottom, right, top)."""
        left, top, right, bottom = self.bb(role, num)
        return left - 10.0, 94.0 - bottom, right - 10.0, 94.0 - top

    def ah(self, role, num):
        """Pad anchor in the HAT frame: always on copper (the box centre of an L-shaped corner pad is not)."""
        pos = self.pad(role, num).GetPosition()
        return TO(pos.x) - 10.0, 94.0 - TO(pos.y)

    def T(self, net, width, pts, layer="F"):
        """Trunk with HAT-frame points."""
        self.trunk(net, width, [self.k(*p) for p in pts], layer)

    def V(self, net, x, y):
        """Via at a HAT-frame point."""
        self.via(net, *self.k(x, y))

    # ---- drawing helpers
    def trunk(self, net, width, pts, layer="F"):
        self.tracks.append((net, width, layer, [tuple(p) for p in pts]))

    def via(self, net, x, y):
        self.vias.append((net, x, y))

    def via_row(self, net, x0, y0, dx, dy, n):
        for i in range(n):
            self.via(net, x0 + i * dx, y0 + i * dy)

    def via_grid(self, net, x0, y0, nx, ny, pitch=0.9):
        for i in range(nx):
            for j in range(ny):
                self.via(net, x0 + i * pitch, y0 + j * pitch)

    def pin_bar(self, net, role, pins, out, reach, bar_w, stub_w=None):
        """Stubs straight out of a row of fine-pitch pins (direction out = (dx, dy) unit vector) onto a bar of width bar_w
        whose centre line is `reach` mm past the pins' outer edges. Returns the bar's end points."""
        pts = [self.c(role, p) for p in pins]
        dx, dy = out
        if dx:
            edge = max(self.bb(role, p)[2] for p in pins) if dx > 0 else min(self.bb(role, p)[0] for p in pins)
            bar = [(edge + dx * reach, y) for _, y in pts]
            for (x, y), (bx, by) in zip(pts, bar):
                self.trunk(net, stub_w or min(0.25, self._pitch(pts) * 0.6), [(x, y), (bx, by)])
            ys = [p[1] for p in bar]
            ends = [(bar[0][0], min(ys)), (bar[0][0], max(ys))]
        else:
            edge = max(self.bb(role, p)[3] for p in pins) if dy > 0 else min(self.bb(role, p)[1] for p in pins)
            bar = [(x, edge + dy * reach) for x, _ in pts]
            for (x, y), (bx, by) in zip(pts, bar):
                self.trunk(net, stub_w or min(0.25, self._pitch(pts) * 0.6), [(x, y), (bx, by)])
            xs = [p[0] for p in bar]
            ends = [(min(xs), bar[0][1]), (max(xs), bar[0][1])]
        if ends[0] != ends[1]:
            self.trunk(net, bar_w, ends)
        return ends

    @staticmethod
    def _pitch(pts):
        if len(pts) < 2:
            return 1.0
        return min(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(pts, pts[1:]))


STAGES = []          # functions f(ctx) registered by @stage


def stage(fn):
    STAGES.append(fn)
    return fn


REV_A_STAGES = []    # rev A charger (BQ25798) and buck (LM61495) copper: kept for reference, not run. Rev B (BQ24133, LM73606)
                     # re-places those areas at gate A and redraws their copper at gate B.


def rev_a_stage(fn):
    REV_A_STAGES.append(fn)
    return fn


# ================================================================== stages (HAT frame; numbers follow gen_pcb PLACE, pads read live)
@stage
def input_12v(c):
    """J1 (and the optional J8) -> F1 -> Q1 source bar; F1 pad 2 -> C2."""
    j1 = c.ch("j_vin", "1"); j8 = c.ch("j_vin_tb", "1")
    f1a = c.ch("f1", "1"); f1b = c.ch("f1", "2"); q1s = c.ch("q_rev", "1"); c2 = c.ch("c_in1", "1")
    y_over = c.bh("j_vin", "2")[3] + 0.4 + 1.0            # clear J1 pin 2 (GND) by 0.4 mm
    c.T("+12V_RAW", 2.0, [j1, (j1[0], y_over), (f1a[0], y_over)])
    c.T("+12V_RAW", 1.4, [j8, (j1[0], j8[1]), (j1[0], y_over)])
    c.T("+12V_F", 2.2, [(f1b[0], 12.9), (q1s[0], 12.9)])
    c.T("+12V_F", 0.9, [(c2[0] - 0.3, c2[1] + 0.6), (c2[0] - 0.3, c.bh("f1", "2")[1] + 0.4)])


@stage
def vin_d(c):
    """Q1 drain -> D1 -> up over the heat pad (F.Cu only) -> C3 -> eFuse IN pins 1-3 (pin 6 is tied by preroute.HAND)."""
    q1d = c.ch("q_rev", "5"); d1 = c.ch("d_tvs", "1"); c3 = c.ch("c_in2", "1")
    c.T("VIN_D", 2.0, [(q1d[0] + 0.8, d1[1]), d1])
    # rev B: the eFuse and C3 sit right of the camera notch (x 45-59 below y 18), so the run climbs to C3's level before it
    xr = min(c3[0] + 0.2, NOTCH_X - 1.7)
    run = [(d1[0], d1[1] + 0.5), (d1[0], 18.0), (xr, 18.0)]
    if xr < c3[0] + 0.2:
        # last leg 1.8 mm along C3's lower half: Q3's AC_S bar runs just above it (selector)
        yl = c.bh("c_in2", "1")[1] + 0.5
        c.T("VIN_D", 2.2, run)
        c.T("VIN_D", 1.8, [(xr, 18.0), (xr, yl), (c3[0], yl)])
    else:
        c.T("VIN_D", 2.2, run + [(xr, c3[1] - 0.3)])
    bar = c.pin_bar("VIN_D", "u_efuse", ["1", "2", "3"], (0, 1), 0.39, 0.5)      # KiCad +y = HAT down
    xr, yb = bar[1][0] - 10.0, 94.0 - bar[1][1]
    c.T("VIN_D", 0.8, [(xr, yb), (c3[0] + 0.0, c.bh("c_in2", "1")[3] - 0.1)])
    # eFuse UVLO (pin 7): the exposed pad sits 0.38 mm above the pin row, so the only way out is down. Run under the row to the
    # UVLO divider's middle node at R1 pad 2 (passing between R3 and R1); on run 24 the router's VIN_D feed to R1 walled it in.
    # via just below pin 7, then L3 to a via beside R1's UVLO pad: F.Cu under pins 8-10 stays free for EF_OVP (pin 8, run 25)
    p7, b7, r12 = c.ah("u_efuse", "7"), c.bh("u_efuse", "7"), c.bh("r_uv1", "2")
    v7 = (p7[0], b7[1] - 0.74)
    vr = (r12[2] + 0.55, (r12[1] + r12[3]) / 2)
    c.T("/EF_UVLO", 0.2, [p7, v7]); c.V("/EF_UVLO", *v7)
    c.T("/EF_UVLO", 0.2, [((r12[0] + r12[2]) / 2, vr[1]), vr]); c.V("/EF_UVLO", *vr)
    c.T("/EF_UVLO", 0.2, [v7, (vr[0] - (vr[1] - v7[1]), v7[1]), vr], layer="L3")


@stage
def selector(c):
    """Rev B input selector. eFuse OUT -> C6 -> the ACFET/RBFET pair Q3 (AO4884: drains 5/6 VIN_EF and 7/8 VIN_AC, common
    source 1/3 AC_S, gates 2/4 AC_G) and up to D11; VIN_AC -> RAC (R44 pad 4). AC_S joins pins 1 and 3 below the part (the
    VIN_D run is kept low for it, vin_d), AC_G joins pins 2 and 4 between the rows. The gate network (R40-R42, C20, C21) sits in
    a column west of Q3; its links are drawn here so the router does not have to thread the column."""
    bar = c.pin_bar("VIN_EF", "u_efuse", ["20", "19", "18"], (0, -1), 0.41, 0.5)      # KiCad -y = HAT up
    yt = c.ch("c_ef_out1", "1")[1]
    x17 = c.bh("u_efuse", "17")[0]                          # NC pin 17: the trunk's round end stays 0.35 mm clear of it
    q = {n: c.ch("q_ac", n) for n in "12345678"}
    c.T("VIN_EF", 1.0, [(x17 - 0.85, yt), (q["6"][0] + 0.3, yt)])                   # over the bar, C6 pad 1 and both drains
    for n in ("5", "6"):
        c.T("VIN_EF", 0.6, [q[n], (q[n][0], yt)])
    xd = c.ch("d_tvs2", "1")[0] - 0.35                      # D11 pad 1, clear of C6's right edge
    c.T("VIN_EF", 1.2, [(xd, yt), (xd, c.bh("d_tvs2", "1")[1] + 0.5)])
    for yv in (yt + 0.8, yt + 1.5):                          # into the L5 VIN_EF island (C20, R38, TP10 hang on it)
        c.V("VIN_EF", xd, yv)
    g20 = c.ch("c_acgd", "2")
    v20 = (c.bh("c_acgd", "2")[2] + 0.49, g20[1])
    c.T("VIN_EF", 0.3, [g20, v20]); c.V("VIN_EF", *v20)
    # VIN_AC: both drains onto a bar that climbs into R44 pad 4
    r4 = c.bh("r_ac", "4")
    yb = r4[1] + 0.04
    for n in ("7", "8"):
        c.T("/VIN_AC", 0.6, [q[n], (q[n][0], yb + 0.2)])
    c.T("/VIN_AC", 0.8, [(q["8"][0], yb), (q["7"][0], yb)])
    xa = (r4[0] + r4[2]) / 2 + 0.03
    c.T("/VIN_AC", 1.4, [(xa, yb), (xa, yb + 1.1)])
    # AC_S: pins 1 and 3 joined on a bar 0.3 mm below the south row (pin 2 between them is AC_G), on to R42 and C21; R41 (CMSRC)
    # is boxed in by R40/R42 and the gate line, so it hops over on L3 to a via on the R42 link
    ys = c.bh("q_ac", "1")[1] - 0.55
    for n in ("1", "3"):
        c.T("/AC_S", 0.6, [q[n], (q[n][0], ys)])
    c.T("/AC_S", 0.5, [(q["1"][0], ys), (q["3"][0], ys)])
    r42, c21, r41 = c.ch("r_acgs", "2"), c.ch("c_acgs", "2"), c.ch("r_cmsrc", "2")
    c.T("/AC_S", 0.4, [(q["1"][0], r42[1]), r42])
    c.T("/AC_S", 0.3, [r42, c21])
    xh = c.bh("r_acgs", "2")[2] + 0.47
    va, vb = (xh, r42[1]), (xh, r41[1] - 0.05)
    c.V("/AC_S", *va); c.V("/AC_S", *vb)
    c.T("/AC_S", 0.25, [va, vb], layer="L3")
    c.T("/AC_S", 0.25, [r41, vb])
    # AC_G: one line between the rows from R40 to pins 2 and 4; R42/C21 tied in the column; C20 down between R41's pads to R40
    r40 = c.ch("r_acdrv", "2")
    c.T("/AC_G", 0.3, [r40, (q["4"][0], r40[1])])
    for n in ("2", "4"):
        c.T("/AC_G", 0.3, [q[n], (q[n][0], r40[1])])
    c.T("/AC_G", 0.3, [c.ch("r_acgs", "1"), c.ch("c_acgs", "1")])
    g = c.ch("c_acgd", "1"); xm = (c.bh("r_cmsrc", "1")[2] + c.bh("r_cmsrc", "2")[0]) / 2
    c.T("/AC_G", 0.15, [g, (g[0], g[1] - 0.6), (xm, g[1] - 1.1), (xm, r40[1] + 0.4), (r40[0] - 0.1, r40[1])])


@stage
def charger_b(c):
    """BQ24133 (U3) pins. PVCC (2, 3) straight down to C8/C9 and over to RAC's SYS pad with three L5 SYS vias; SW (24, 1) onto
    a block into L1 pad 1; BTST and REGN to their caps C15/C17; PGND (22, 23) into the exposed pad, which gets five GND vias
    (gate B allows them in via_in_pad.py: the pad is solid GND and the vias sit on the paste-window gaps). The east pins escape
    to two staggered via columns; ACP/ACN run on L3 to vias beside RAC and SRP/SRN on F.Cu from RSR, each pair through its
    filter caps (TI 10.1: sense leads together, filter caps by the IC's side of the run)."""
    p = {n: c.ch("u_chg", n) for n in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "15", "16", "19", "20", "21", "22", "23", "24")}
    east = c.bh("u_chg", "2")[2]                             # outer end of the east pins
    west = c.bh("u_chg", "23")[0]                            # outer end of the west pins
    # PVCC/SYS
    xs = east - 0.3
    c8, c9, c10 = c.ch("c_pvcc1", "1"), c.ch("c_pvcc2", "1"), c.ch("c_pvcc_hf", "1")
    c.T("SYS", 0.6, [(xs, p["3"][1] - 0.15), (xs, c8[1])])
    c.T("SYS", 1.0, [c8, c9])
    r1 = c.bh("r_ac", "1")
    ysy = c10[1] - 0.12
    # L5 SYS vias: none inside the Pi heat pad's bare opening (HEAT + 0.4 mm, x < 39.6 and y < 29.2 here), so a row
    # east of it and a column up RAC pad 1's east side
    hx = HEAT[2] + 0.4 + VIA_D / 2 + 0.005
    xe = r1[2] + 0.43
    c.T("SYS", 0.6, [(xs, ysy), (xe, ysy)])
    c.T("SYS", 1.2, [(r1[0] + 0.83, r1[1] - 0.16), (r1[0] + 0.83, r1[1] + 0.54)])
    c.T("SYS", 0.5, [(xe, ysy), (xe, ysy + 1.6)])
    for xv, yv in ((hx, ysy), (hx + 0.75, ysy), (xe, ysy), (xe, ysy + 0.8), (xe, ysy + 1.6)):
        c.V("SYS", xv, yv)
    # C10's GND pad gets a via beside it (C8/C9's GND pads stay on the pour: a via under them would sit in the heat pad)
    g10 = c.ch("c_pvcc_hf", "2"); v10 = (g10[0] + 0.7, g10[1])
    c.T("GND", 0.3, [g10, v10]); c.V("GND", *v10)
    # SW: both pins onto a block straight into L1 pad 1; C15 (BTST cap) SW side along the pins
    ysw = c.bh("u_chg", "24")[1]
    for n in ("24", "1"):
        c.T("/SW1", 0.28, [p[n], (p[n][0], ysw - 0.85)])
    c.T("/SW1", 1.5, [(p["24"][0] + 0.25, ysw - 1.45), (p["1"][0] - 0.25, ysw - 1.45)])
    l1 = c.bh("l_chg", "1")
    xm = (p["24"][0] + p["1"][0]) / 2
    c.T("/SW1", 1.5, [(xm, ysw - 1.45), (xm, l1[3] - 0.8)])
    s15 = c.ch("c_bst", "2")
    c.T("/SW1", 0.3, [s15, (p["24"][0], s15[1])])
    # BTST and REGN to their caps, outside the west pin row; C17's GND pad gets its own via
    b15, r17 = c.ch("c_bst", "1"), c.ch("c_regn", "1")
    xb, xr = west - 0.4, west - 0.85
    c.T("CHG_BTST", 0.2, [b15, (xb, b15[1]), (xb, p["21"][1]), p["21"]])
    c.T("REGN", 0.15, [r17, (xr, r17[1]), (xr, p["20"][1]), p["20"]])
    g17 = c.ch("c_regn", "2"); v17 = (c.bh("c_regn", "2")[0] - 0.54, g17[1])
    c.T("GND", 0.3, [g17, v17]); c.V("GND", *v17)
    # PGND 22/23 into the exposed pad's corner
    ep = c.bh("u_chg", "25")
    ym = (p["22"][1] + p["23"][1]) / 2
    c.T("GND", 0.25, [p["23"], p["22"]])
    c.T("GND", 0.25, [(p["23"][0], ym), (ep[0] - 0.13, ym), (ep[0] + 0.12, ym + 0.25), (ep[0] + 0.12, ep[1] + 0.25)])
    xe, ye = (ep[0] + ep[2]) / 2, (ep[1] + ep[3]) / 2
    for dx, dy in ((0, -1.0), (0, 0), (0, 1.0), (-0.7, 0), (0.7, 0)):
        c.V("GND", xe + dx, ye + dy)
    # east escapes: two via columns (0.5 mm pin pitch, 1.0 mm via pitch per column)
    x1, x2 = east + 0.55, east + 1.3
    for n, net, xv in (("4", "CHG_AVCC", x2), ("5", "ACN", x1), ("6", "ACP", x2), ("7", "CHG_CMSRC", x1),
                       ("8", "CHG_ACDRV", x2), ("9", "CHG_STAT", x1)):
        c.T(net, 0.15, [p[n], (xv, p[n][1])])
        c.V(net, xv, p[n][1])
    # ACN/ACP on L3 to vias beside RAC's sense pads, F.Cu stubs into the pads
    r2, r3 = c.ch("r_ac", "2"), c.ch("r_ac", "3")
    vn = (c.bh("r_ac", "2")[2] + 0.5, c.bh("r_ac", "2")[1] - 0.04)
    vp = (c.bh("r_ac", "3")[0] - 0.5, r3[1] + 0.26)
    c.T("ACN", 0.15, [(x1, p["5"][1]), (vn[0] - 0.7, p["5"][1]), vn], layer="L3")     # 0.15 mm: between the column-2 vias
    c.T("ACP", 0.15, [(x2, p["6"][1]), (x2 + 0.85, vp[1]), vp], layer="L3")
    c.V("ACN", *vn); c.V("ACP", *vp)
    c.T("ACN", 0.2, [r2, (vn[0] - 0.39, r2[1]), vn])
    c.T("ACP", 0.2, [vp, r3])
    # input filter: C13 across ACP/ACN, C14 ACP to GND (R44 side)
    c13p, c13n, c14p = c.ch("c_acpn", "1"), c.ch("c_acpn", "2"), c.ch("c_acp", "1")
    c.T("ACN", 0.2, [r2, (r2[0], r2[1] + 0.76), c13n])
    yo = c.bh("r_ac", "3")[3] + 0.76
    c.T("ACP", 0.2, [r3, (r3[0], yo), (c14p[0], yo), c14p])
    c.T("ACP", 0.2, [c14p, (c14p[0], c13p[1] + 0.11), (c13p[0], c13p[1] + 0.11)])
    # SRP/SRN (charge-current sense across RSR) through C16 (across) and C22 (SRN to GND) to pins 16/15
    s3, s2 = c.ch("r_sr", "3"), c.ch("r_sr", "2")
    c16p, c16n, c22n = c.ch("c_srpn", "1"), c.ch("c_srpn", "2"), c.ch("c_srn", "1")
    y_srp = c.bh("c_srpn", "1")[1] + 0.01
    c.T("SRP", 0.2, [s3, (s3[0], y_srp), (c16p[0], y_srp), c16p])
    c.T("SRP", 0.2, [(c16p[0], p["16"][1]), p["16"]])
    xv_ = c.bh("c_bhf2", "2")[2] + 0.44                       # east of the buck's input caps C34/C35
    y_srn = c.bh("r_sr", "1")[3] + 0.36
    c.T("SRN", 0.2, [s2, (s2[0], y_srn), (xv_, y_srn), (xv_, c22n[1]), c22n, c16n])
    xk = west - 0.55
    c.T("SRN", 0.2, [c16n, (xk, c16n[1]), (xk + 0.3, c16n[1] - 0.3), (xk + 0.3, p["15"][1]), p["15"]])
    g22 = c.ch("c_srn", "2"); v22 = (g22[0] - 0.9, g22[1])
    c.T("GND", 0.3, [g22, v22]); c.V("GND", *v22)


@stage
def battery_b(c):
    """Pack side of the BQ24133. BAT: R14 pad 4 -> the battery FET Q4's drains (5-8) and RSR's BAT pad on one block, then to the
    pack caps C24/C25. SYS: Q4's sources (1-3) onto a bar down to C18/C19 with five L5 SYS vias (4.7 A from the pack at 6 V when
    the Pi draws 5 A). CHG_L: L1 pad 2 straight up into RSR pad 4. BAT_G: Q4 gate to its 1k (R43)."""
    q = {n: c.ch("q_bat", n) for n in "12345678"}
    r4 = c.bh("r_shunt", "4")
    yb = c.bh("q_bat", "5")[3] + 0.4
    c.T("BAT", 1.4, [(r4[0] + 0.71, yb), (q["5"][0] - 0.2, yb)])
    c24, c25 = c.ch("c_bat1", "1"), c.ch("c_bat2", "1")
    c.T("BAT", 1.0, [(r4[0] + 0.71, yb - 0.25), (c24[0], yb - 0.25), c24])
    c.T("BAT", 0.8, [c24, c25])
    # SYS
    ysb = c.bh("q_bat", "1")[1] - 0.2
    for n in "123":
        c.T("SYS", 0.6, [q[n], (q[n][0], ysb)])
    c18, c19 = c.ch("c_sys1", "1"), c.ch("c_sys2", "1")
    xw = c.bh("c_sys1", "1")[2] - 0.35
    xq = q["3"][0] + 0.47                                   # bar runs on past pin 3 to a fourth via, clear of the gate pin 4
    c.T("SYS", 0.6, [(xw, ysb), (xq, ysb)])
    c.T("SYS", 0.7, [(xw, ysb), (xw, c18[1])])
    c.T("SYS", 1.0, [c18, c19])
    for xv in (20.4, 21.63, 22.9, xq):
        c.V("SYS", xv, ysb)
    # four more in the gap between C18's pads, on a 1.2 mm stub down from the bar, so no via takes over 1.5 A
    xg = (c.bh("c_sys1", "1")[2] + c.bh("c_sys1", "2")[0]) / 2
    c.T("SYS", 1.2, [(xg, ysb), (xg, ysb - 1.75)])
    for dx in (-0.35, 0.35):
        for dy in (-1.0, -1.75):
            c.V("SYS", xg + dx, ysb + dy)
    xl = c.bh("c_sys1", "1")[0] - 0.5
    for y in (c18[1] - 0.35, c19[1]):
        c.T("SYS", 0.5, [(xl, y), (c18[0], y)]); c.V("SYS", xl, y)
    # C23 (SYS HF): SYS pad round below its GND pad to C18, GND pad up to its own via
    s23, g23 = c.ch("c_sys_hf", "1"), c.ch("c_sys_hf", "2")
    yl = c18[1] + 0.5
    c.T("SYS", 0.4, [s23, (s23[0], yl), (c18[0] - 0.3, yl)])
    vg = (g23[0], c.bh("c_sys_hf", "2")[3] + 0.48)
    c.T("GND", 0.3, [g23, vg]); c.V("GND", *vg)
    # gate, inductor link
    r43 = c.ch("r_batdrv", "2")
    c.T("BAT_G", 0.25, [(q["4"][0], r43[1]), r43])
    l2, s4 = c.bh("l_chg", "2"), c.bh("r_sr", "4")
    xc = (s4[0] + s4[2]) / 2 - 0.25
    c.T("/CHG_L", 1.6, [(xc, l2[3] - 0.3), (xc, s4[1] + 0.4)])


@stage
def buck_b(c):
    """LM73606 (U5) pins, TI 11.1. VIN (20-22) on a bar into the HF caps C34/C35, whose SYS pads take four L5 vias in a row
    west of them (plus one at C34) and the bulk caps C32/C33 two more; PGND (23-26) into the exposed pad and C34/C35's GND
    pads; SW (1-5) on a bar to C29 and straight up into L2 pad 1; CB (6) to C29; VCC (7) to C30 and, by L3 under the part, to
    SYNC (17, tied high: FPWM); BIAS (8) by a via beside the pin and L4 to the output trunk; RT, FB, EN and PG to their parts.
    +5V_BUCK: L2 pad 2 -> the output caps -> the ORing FET Q2's source on a 2.4 mm trunk. The FB divider's top senses at the
    output on its own F.Cu track (C31, the optional feed-forward cap, on the way)."""
    p = {str(n): c.ch("u_buck", str(n)) for n in range(1, 31)}
    top, bot = c.bh("u_buck", "1")[3], c.bh("u_buck", "20")[1]
    ep = c.bh("u_buck", "31")
    # VIN
    yv = bot - 0.33
    for n in ("20", "21", "22"):
        c.T("SYS", 0.25, [p[n], (p[n][0], yv)])
    c.T("SYS", 0.35, [(p["20"][0], yv), (p["22"][0], yv)])
    c34, c35 = c.ch("c_bhf1", "1"), c.ch("c_bhf2", "1")
    # L5 SYS vias for the 4.7 A pack current. The HF caps' SYS pads sit on a 1.6 mm strip (two 0.8 mm runs) with a column of
    # three vias in it, and a 0.7 mm block west of C35 takes three more: on a single 0.8 mm neck the via nearest the pins
    # took 1.8 A. The strip stays clear of AGND (pin 19) and EN above and of the SRN run below.
    xn = c.bh("c_bhf1", "1")[2] - 0.38
    xa = xn - 0.79
    yk = c35[1]
    c.T("SYS", 0.8, [(xn, yv), (xn, yk)])
    c.T("SYS", 0.8, [(xa, yk - 0.05), (xa, c34[1] + 0.23)])
    for yy in (yk - 0.05, yk + 0.65, yk + 1.35):
        c.V("SYS", xa, yy)
    c.T("SYS", 0.7, [(21.3, yk - 0.05), (xa, yk - 0.05)])
    c.T("SYS", 0.5, [(20.9, yk - 0.1), (21.3, yk - 0.05)])
    for xv in (20.9, 21.6, 22.3):
        c.V("SYS", xv, yk - 0.1)
    c32, c33 = c.ch("c_bin1", "1"), c.ch("c_bin2", "1")
    c.T("SYS", 1.0, [c32, c33])
    yb = c.bh("c_bin1", "1")[3] + 0.6
    for cc in (c32, c33):
        c.T("SYS", 0.6, [cc, (cc[0], yb)]); c.V("SYS", cc[0], yb)
    # PGND, AGND and the GND side pins into the exposed pad; vias in it on the paste-window gaps and one beside each side row
    for n in ("19", "23", "24", "25"):
        c.T("GND", 0.25, [p[n], (p[n][0], ep[1] + 0.27)])
    c.T("GND", 0.25, [p["26"], (p["26"][0], ep[1] - 0.13), (ep[2] - 0.1, ep[1] + 0.17)])
    g34, g35 = c.ch("c_bhf1", "2"), c.ch("c_bhf2", "2")
    c.T("GND", 0.3, [p["23"], (p["23"][0], bot - 0.2), (g34[0], g34[1] + 0.3), g34])
    c.T("GND", 0.4, [g34, g35])
    for side, pins, xb in (("w", ("12", "13", "14", "15"), c.ch("u_buck", "12")[0]), ("e", ("27", "28", "29", "30"), c.ch("u_buck", "27")[0])):
        ys = [p[n][1] for n in pins]
        c.T("GND", 0.3, [(xb, min(ys)), (xb, max(ys))])
        xin = ep[0] + 0.3 if side == "w" else ep[2] - 0.3
        for y in ys:
            c.T("GND", 0.25, [(xb, y), (xin, y)])
    vw, ve = (20.2, 37.7), (27.6, 37.3)
    c.T("GND", 0.3, [(c.ch("u_buck", "12")[0], vw[1]), vw]); c.V("GND", *vw)
    c.T("GND", 0.3, [(c.ch("u_buck", "27")[0], ve[1]), ve]); c.V("GND", *ve)
    for xv in (22.74, 23.90, 25.06):
        c.V("GND", xv, 37.73)
    # SW, CB
    ends = c.pin_bar("/SW5", "u_buck", ["5", "4", "3", "2", "1"], (0, -1), 0.3, 0.4)
    ysw = 94.0 - ends[0][1]
    s29 = c.ch("c_boot", "2")
    c.T("/SW5", 0.3, [(s29[0], ysw), s29])
    l2a = c.bh("l_buck", "1")
    c.T("/SW5", 1.6, [(26.0, ysw), (26.0, l2a[1] + 0.8)])
    c.T("CB5", 0.25, [p["6"], c.ch("c_boot", "1")])
    # VCC: pin 7 -> C30 (left of CB's run); C30 -> via -> L3 under the part -> via -> SYNC pin 17
    v30 = c.ch("c_vcc5", "1")
    c.T("VCC5", 0.15, [p["7"], (p["7"][0], top + 0.77), (v30[0] + 0.15, v30[1] - 0.12)])
    vn = (21.895, c.bh("c_vcc5", "1")[3] + 0.3)
    c.T("VCC5", 0.15, [(c.bh("c_vcc5", "1")[0] + 0.06, v30[1] + 0.08), vn]); c.V("VCC5", *vn)
    vs = (p["17"][0], bot - 0.63)
    c.T("VCC5", 0.2, [p["17"], vs]); c.V("VCC5", *vs)
    c.T("VCC5", 0.2, [vn, vs], layer="L3")
    g30 = c.ch("c_vcc5", "2"); vg30 = (g30[0], c.bh("c_vcc5", "2")[3] + 0.39)
    c.T("GND", 0.3, [g30, vg30]); c.V("GND", *vg30)
    # BIAS: via just above pin 8 (C30 sits 0.3 mm higher for it), L4 up to a via in the output trunk
    vb = (p["8"][0], top + 0.47)
    c.T("+5V_BUCK", 0.2, [p["8"], vb]); c.V("+5V_BUCK", *vb)
    vt = (23.6, 46.6)
    c.T("+5V_BUCK", 0.2, [vb, (vt[0], vb[1] + (vt[0] - vb[0])), vt], layer="L4"); c.V("+5V_BUCK", *vt)
    # RT, FB, EN, PG
    rt = c.ch("r_rt", "1")
    c.T("RT5", 0.15, [p["9"], (p["9"][0], top + 0.17), (rt[0] + 0.14, rt[1] - 0.2)])
    f17, f18 = c.ch("r_fbt", "2"), c.ch("r_fbb", "1")
    yf = (c.bh("r_fbb", "1")[3] + c.bh("r_fbt", "2")[1]) / 2
    c.T("FB5", 0.15, [p["11"], (p["11"][0], yf), (f18[0], yf)])
    c.T("FB5", 0.2, [f18, f17])
    en = c.ch("r_en5", "2")
    c.T("EN5", 0.15, [p["18"], (p["18"][0], en[1]), en])
    tp = c.ch("tp_pg5", "1")
    yp = bot - 0.33
    c.T("BUCK_PG", 0.15, [p["16"], (p["16"][0], yp + 0.4), (p["16"][0] - 0.4, yp), (tp[0] + 0.8, yp), (tp[0], yp + 0.8), tp])
    for role, num, dy in (("r_fbb", "2", -0.75), ("r_rt", "2", 0.8)):
        g = c.ch(role, num); v = (g[0], g[1] + dy)
        c.T("GND", 0.3, [g, v]); c.V("GND", *v)
    # output: L2 pad 2 -> C36/C37 (and C38/C39 below them) -> Q2 source
    q2 = c.bh("q_or", "1"); c36 = c.ch("c_bout1", "1"); l2b = c.ch("l_buck", "2")
    yo = c36[1]
    c.T("+5V_BUCK", 2.4, [((q2[0] + q2[2]) / 2, yo), (l2b[0] - 1.2, yo), (l2b[0], c.bh("l_buck", "2")[1] + 0.75)])
    # FB top: R17 pad 1 -> C31 pad 1 -> west of C38 -> into the trunk
    t17, t31 = c.ch("r_fbt", "1"), c.ch("c_ff", "1")
    xo = c.bh("c_bout3", "2")[0] - 0.37
    c.T("+5V_BUCK", 0.2, [t17, t31, (xo, t31[1] - (xo - t31[0])), (xo, yo - 1.05)])


@rev_a_stage
def vin_ef(c):
    """eFuse OUT pins 18-20 -> C6 and D11; -> C8 -> C10 -> charger VBUS pins 2/3 (pin 8 is VAC2 sense, routed)."""
    bar = c.pin_bar("VIN_EF", "u_efuse", ["20", "19", "18"], (0, -1), 0.41, 0.5)   # KiCad -y = HAT up
    (xl, yl), (xr, yr) = [(p[0] - 10.0, 94.0 - p[1]) for p in bar]
    c6 = c.ch("c_ef_out1", "1"); c8 = c.ch("c_vbus1", "1"); c10 = c.ch("c_vbus_hf", "1"); d11 = c.ch("d_tvs2", "1")
    c.T("VIN_EF", 1.0, [((xl + xr) / 2 + 0.3, yl), (c6[0], c6[1] - 0.6)])
    c.T("VIN_EF", 1.0, [c6, d11])
    c.T("VIN_EF", 1.0, [(xl, yl), c8, c10])
    ends = c.pin_bar("VIN_EF", "u_chg", ["2", "3"], (1, 0), 0.35, 0.2)
    xb, yb = ends[0][0] - 10.0, 94.0 - (ends[0][1] + ends[1][1]) / 2
    c.T("VIN_EF", 0.6, [(xb, yb), c10])
    # U3 pin 8 (VAC2 sense, no current) is boxed in by C15: escape via beside it, inside the L5 VIN_EF region. (A second via at
    # the C8/C10 midpoint landed in C8's pad, round-3 review PC-5; the router joins the escape via if the L5 fill does not.)
    p8 = c.ch("u_chg", "8"); x8 = c.bh("u_chg", "8")[2] + 0.45
    c.T("VIN_EF", 0.2, [p8, (x8, p8[1])])
    c.V("VIN_EF", x8, p8[1])
    # C10 (VBUS HF cap) GND pad sits between the VIN_EF trunk and the charger: its own via above it (the pour alone reaches
    # it with one thermal spoke)
    g10 = c.ch("c_vbus_hf", "2"); yg = c.bh("c_vbus_hf", "2")[3] + 0.55
    c.T("GND", 0.3, [g10, (g10[0], yg)])
    c.V("GND", g10[0], yg)


@rev_a_stage
def charger_pins(c):
    """BQ25798 bottom pin row (rot 180): SYS 25, SW2 26, PGND 27, SW1 28, PMID 29 fan out to their caps and L1; PGND drops
    through L1's pad gap onto a via column."""
    p = {n: c.ch("u_chg", n) for n in ("25", "26", "27", "28", "29")}
    ybot = c.bh("u_chg", "26")[1]                        # bottom edge of the pin row
    y1 = ybot - 0.45
    l1a, l1b = c.ch("l_chg", "1"), c.ch("l_chg", "2")
    # SW1 -> L1 pad 1 (right)
    x = p["28"][0]
    c.T("/SW1", 0.2, [p["28"], (x, y1)])
    c.T("/SW1", 0.3, [(x, y1), (x, y1 - 0.45)])
    c.T("/SW1", 0.35, [(x, y1 - 0.45), (x + 0.75, y1 - 1.2)])
    c.T("/SW1", 0.6, [(x + 0.75, y1 - 1.2), (x + 1.65, y1 - 2.55)])
    c.T("/SW1", 1.2, [(x + 1.65, y1 - 2.55), (l1a[0], l1a[1] + 1.4)])
    # BTST1 cap C15 (right of the package, above pin 4) to SW1: via under the IC at pin 28's inner end (TI 8.4.2), 0.3 mm on L4
    # through the gap between the VAC2 escape via and C10's GND via, via beside C15's SW1 pad. The router had closed this
    # gate-drive loop with a 34 mm detour, 18 mm of it on L4 (round-3 review PC-1).
    vu = (x, c.bh("u_chg", "28")[3] + 0.55)
    s15, b15 = c.ch("c_bst1", "2"), c.bh("c_bst1", "2")
    vc = (b15[2] + 0.54, b15[3] + 0.29)
    xs = s15[0] + 0.2
    c.T("/SW1", 0.2, [p["28"], vu]); c.V("/SW1", *vu)
    c.T("/SW1", 0.3, [s15, vc]); c.V("/SW1", *vc)
    c.T("/SW1", 0.3, [vc, (xs, vc[1] - (vc[0] - xs)), (xs, vu[1] + 0.4), (xs - 0.4, vu[1]), vu], layer="L4")
    # SW2 -> L1 pad 2 (left)
    x = p["26"][0]
    c.T("/SW2", 0.2, [p["26"], (x, y1 - 0.25)])
    c.T("/SW2", 0.3, [(x, y1 - 0.25), (x - 0.6, y1 - 0.85)])
    c.T("/SW2", 0.4, [(x - 0.6, y1 - 0.85), (x - 0.6, y1 - 1.95)])
    c.T("/SW2", 0.8, [(x - 0.6, y1 - 1.95), (l1b[0] + 0.5, l1b[1] + 1.2)])
    # PGND 27 -> via column in L1's pad gap
    x = p["27"][0]
    c.T("GND", 0.25, [p["27"], (x, y1 - 1.55)])
    ylo = c.bh("l_chg", "1")[1] + 1.3
    c.T("GND", 0.6, [(x, y1 - 1.55), (x, ylo)])
    yv = y1 - 1.1
    while yv >= ylo - 0.01:
        c.V("GND", x, yv)
        yv -= 0.9
    # PMID 29 -> C14 -> C11 -> C12 -> C13
    x = p["29"][0]
    c14, c11, c12, c13 = c.ch("c_pmid_hf", "1"), c.ch("c_pmid1", "1"), c.ch("c_pmid2", "1"), c.ch("c_pmid3", "1")
    c.T("PMID", 0.2, [p["29"], (x, y1 + 0.1)])
    c.T("PMID", 0.25, [(x, y1 + 0.1), (x + 0.6, y1 - 0.15)])
    c.T("PMID", 0.4, [(x + 0.6, y1 - 0.15), c14])         # C14 stands upright: PMID pad on top, GND pad below
    c.T("PMID", 0.8, [c14, c11, c12])
    c12r = c.bh("c_pmid2", "1")[2]
    c.T("PMID", 0.6, [(c12r - 0.4, c12[1]), (c12r + 1.35, c12[1] - 1.2), (c12r + 1.35, c13[1] + 1.6), c13])
    # C14 (PMID HF, TI's priority-1 cap) GND pad: two vias right beside it. The SW1 fan walls it off from pin 27 on F.Cu, so
    # without them the loop closed ~20 mm round through the pour (round-3 review PC-2); now straight down to L2 and the PGND column
    g14 = c.ch("c_pmid_hf", "2")
    c.T("GND", 0.3, [g14, (g14[0] + 0.6, g14[1]), (g14[0] + 0.6, g14[1] - 0.75)])
    c.V("GND", g14[0] + 0.6, g14[1]); c.V("GND", g14[0] + 0.6, g14[1] - 0.75)
    # SYS 25 -> C23 -> C18, then a via row above C18 into the L4 SYS trunk
    x = p["25"][0]
    c23, c18 = c.ch("c_sys_hf", "1"), c.ch("c_sys1", "1")
    c.T("SYS", 0.2, [p["25"], (x, y1 + 0.05)])
    c.T("SYS", 0.4, [(x, y1 + 0.05), (c23[0], y1 + 0.05), c23])
    c.T("SYS", 0.8, [c23, (c18[0], c23[1])])
    c.T("SYS", 0.8, [(c18[0], c23[1]), c18])
    yv = c23[1] + 0.47
    xs = [c18[0] - 0.4 - 0.8 * i for i in range(3)]
    c.T("SYS", 0.6, [(c18[0], c23[1]), (c18[0], yv), (xs[-1], yv)])
    for xv in xs:
        c.V("SYS", xv, yv)
    # C23 (SYS HF) GND pad: SW2 runs between it and PGND, so it gets its own via on the far side
    g23 = c.ch("c_sys_hf", "2")
    c.T("GND", 0.3, [g23, (g23[0] - 0.7, g23[1] - 0.32)])
    c.V("GND", g23[0] - 0.7, g23[1] - 0.32)
    # SDRV (pin 24, the L-shaped bottom-left corner pad) is boxed in by BAT above and SYS below: stub off the pad's horizontal
    # bar (its anchor; the box centre is in the empty corner of the L) to an escape via right beside it
    a24 = c.ah("u_chg", "24"); x24 = c.bh("u_chg", "24")[0]
    sdv = (x24 - 0.5, a24[1] - 0.25)
    c.T("/SDRV", 0.2, [a24, (x24 - 0.15, a24[1]), sdv])
    c.V("/SDRV", *sdv)
    # ... then on L3 down between the SYS via row, C23's GND via and the vias under C18 to C26 (1 nF, TI: required when no
    # ship FET is fitted), which sits in the GND pour left of L1. Every other way out is walled by the L4 SYS trunk.
    gv = (g23[0] - 0.7, g23[1] - 0.32)
    xr0 = c.ch("c_sys1", "1")[0] - 0.4                    # right-hand via of the row above C18
    xa = (xr0 + gv[0]) / 2
    xb = gv[0] - 0.3
    s26 = c.ch("c_sdrv", "1"); v26 = (s26[0], c.bh("c_sdrv", "1")[1] - 0.45)
    yd = v26[1] + (xb - v26[0])                           # 45 degree run down to C26's via
    c.T("/SDRV", 0.2, [sdv, (xa, sdv[1] - (sdv[0] - xa)), (xa, gv[1] - 0.3), (xb, gv[1] - 0.3 - (xb - xa)), (xb, yd), v26],
        layer="L3")
    c.V("/SDRV", *v26)
    c.T("/SDRV", 0.2, [v26, s26])
    # QON (pin 12, top row) is hemmed in by the CE/SCL/SDA/TS escapes on its left: short stub up and right over the GND pins
    # 10/11 (tied inward) to its own via, so the router only has to take it from there to the test pad
    q = c.ah("u_chg", "12"); qt = c.bh("u_chg", "12")[3]
    qv = (q[0] + 0.6, qt + 0.55)
    c.T("/QON", 0.2, [q, (q[0], qt + 0.1), (qv[0] - 0.15, qv[1]), qv])
    c.V("/QON", *qv)
    # the rest of the top row: CE (13), SCL (14) and SDA (15) escape straight up to staggered vias. The package interior is taken
    # by the ILIM_HIZ/REGN link, so SDA can no longer dive inward, and Freerouting left SCL boxed in on run 24.
    for pin, net, dx, rise in (("13", "/CHG_CE", 0.25, 0.9), ("14", "/I2C_SCL", 0.0, 1.6), ("15", "/I2C_SDA", -0.25, 0.9)):
        a = c.ah("u_chg", pin); top = c.bh("u_chg", pin)[3]
        v = (a[0] + dx, top + 0.75 + (rise - 0.9))
        pts = [a, (a[0], top + 0.35)] + ([(v[0], top + 0.35 + abs(dx))] if dx else []) + [v]
        c.T(net, 0.15, pts)
        c.V(net, *v)
    # ILIM_HIZ (pin 17, left column) is tied to REGN (pin 5, right column: maximum input current limit, TI). Fenced in on the
    # outside by C16 and the TS escape, so: a via just inside each pin under the package, joined on L3 below the pin-10/11 GND via.
    # The router then only has to bring C17, R8 and R12 onto the net.
    i17, r17 = c.ah("u_chg", "17"), c.bh("u_chg", "17")[2]
    p5, l5 = c.ah("u_chg", "5"), c.bh("u_chg", "5")[0]
    va, vb = (r17 + 0.6, i17[1] - 0.05), (l5 - 0.45, p5[1])
    yl = vb[1] + 0.2
    c.T("REGN", 0.2, [i17, va]); c.T("REGN", 0.2, [p5, vb])
    c.V("REGN", *va); c.V("REGN", *vb)
    c.T("REGN", 0.2, [va, (va[0] + (va[1] - yl), yl), (vb[0] - 0.2, yl), vb], layer="L3")
    # BATP (pin 18, under ILIM_HIZ) escapes inward to a via below that link (Freerouting left it boxed in on run 15); the
    # router takes it from the via down to R11
    b18, r18 = c.ah("u_chg", "18"), c.bh("u_chg", "18")[2]
    vp = (r18 + 0.45, b18[1] - 0.35)                        # 0.175 mm clear of pin 19's inner end
    c.T("/BATP", 0.15, [b18, (r18, b18[1]), vp])
    c.V("/BATP", *vp)
    # ... and on down to C27 / R11 (the 100R to the pack) on L4: Freerouting and the repair both left it open on run 17. It runs
    # down the east side of the channel between C23's GND via and the SW2 bottom-layer via, so TS and PROG keep the west side.
    r11 = c.ch("r_batp", "2"); c27 = c.ch("c_batp", "1")
    vq = (c27[0], c.bh("c_batp", "1")[3] + 0.6)
    xl = vp[0] - 0.6
    c.T("/BATP", 0.15, [vp, (xl, vp[1] - 0.6), (xl, vq[1] + 0.6), (xl - 0.6, vq[1]), vq], layer="L4")
    c.V("/BATP", *vq)
    c.T("/BATP", 0.2, [c27, vq, r11])
    # C16 (BTST2 cap, left of U3 above the BAT trunk) reaches SW2 on the bottom layer: via beside its SW2 pad, B.Cu between the
    # SDRV escape via and the SYS via row, via on the SW2 trunk's vertical section below the pins
    s16 = c.ch("c_bst2", "2")
    va = (c.bh("c_bst2", "2")[0] - 0.55, s16[1] - 0.2)      # 0.2 mm low: leaves room for R18's GND via above (buck_fb)
    xsw = p["26"][0] - 0.6
    vb = (xsw, y1 - 1.4)
    syv = (c.ch("c_sys1", "1")[0] - 0.4, c.ch("c_sys_hf", "1")[1] + 0.47)
    mid = ((sdv[0] + syv[0]) / 2, (sdv[1] + syv[1]) / 2)
    c.T("/SW2", 0.3, [s16, va]); c.V("/SW2", *va); c.V("/SW2", *vb)
    c.T("/SW2", 0.4, [va, mid, (vb[0] - 0.75, vb[1] + 0.75), vb], layer="B")
    # two more vias under C18's SYS pad (between C18 and L1)
    yb = c.bh("c_sys1", "1")[1] - 0.68
    c.T("SYS", 0.8, [c18, (c18[0], yb)])
    for xv in (c18[0], c18[0] - 0.8):
        c.V("SYS", xv, yb)
    c.T("SYS", 0.6, [(c18[0], yb), (c18[0] - 0.8, yb)])


@rev_a_stage
def sys_trunk(c):
    """SYS on L4 from the via row above C18 round the left of R14 to the buck: vias at C33/C21 (VIN2 side) and a branch
    under U5 to C32 (VIN1 side)."""
    c18 = c.ch("c_sys1", "1"); c23 = c.ch("c_sys_hf", "1")
    yv = c23[1] + 0.47
    x0 = c18[0] - 0.4 - 1.6
    c33 = c.ch("c_bin2", "1"); c21 = c.ch("c_sys4", "1"); c32 = c.ch("c_bin1", "1"); c34 = c.ch("c_bhf1", "1")
    xl = 17.8
    ytop = c.bh("c_bin2", "1")[1] - 0.75
    yb = c.bh("c_sys1", "1")[1] - 0.68
    xv_last = c18[0] - 0.4 - 1.6                           # left end of the via row above C18
    # L4 only: a copy on L3 would wall off every signal leaving the charger westward (L4 is already blocked by this trunk);
    # the power gate passes on L4 alone
    lay = "L4"
    # 1.2 mm over the via row (a 2.5 mm round end would reach the SDRV escape via beside the charger), then 2.5 mm
    c.T("SYS", 1.2, [(c18[0] - 0.4, yv), (xv_last, yv)], layer=lay)
    c.T("SYS", 2.5, [(xv_last + 0.4, yv), (xl, yv), (xl, ytop)], layer=lay)
    c.T("SYS", 1.2, [(c18[0] - 0.4, yv), (c18[0] - 0.4, yb)], layer=lay)     # down to the vias under C18
    c.T("SYS", 1.2, [(xl, yv), (xl, 27.2)], layer=lay)                          # down to the bulk-cap column
    # SYS bulk caps C19/C20/C22 (column left of R14): tie their SYS pads and drop onto the trunk
    cs = sorted((c.ch(r, "1") for r in ("c_sys2", "c_sys3", "c_sys5")), key=lambda q: q[1])
    c.T("SYS", 0.8, [cs[0], cs[-1]])
    c.T("SYS", 0.8, [cs[-1], (xl - 0.3, 27.2)])
    c.V("SYS", xl - 0.3, 27.2)
    c.T("SYS", 2.0, [(c21[0], ytop), (c33[0], ytop)], layer="L4")
    for xv in (c21[0] + 1.1, c33[0] - 1.2, c33[0] - 0.4):      # clear of the buck boot cap C29 right of C33
        c.V("SYS", xv, ytop)
    for xv in (c21[0] + 1.5, c33[0] - 0.8):                      # second row
        c.V("SYS", xv, ytop - 0.8)
    # top-layer bar over both via rows, so every via carries current into the C33 -> C35 -> pin 2 path
    c.T("SYS", 1.6, [(c21[0] + 1.1, ytop - 0.4), (c33[0] - 0.8, ytop - 0.4)])
    c.T("SYS", 0.8, [(c33[0] - 0.8, ytop - 0.4), (c33[0] - 0.4, ytop)])
    c.T("SYS", 0.8, [(c21[0] + 1.1, ytop), c21])
    c.T("SYS", 0.8, [(c33[0] - 0.4, ytop), (c33[0], c33[1])])
    c35, pin2, c34, pin14 = c.ch("c_bhf2", "1"), c.ch("u_buck", "2"), c.ch("c_bhf1", "1"), c.ch("u_buck", "14")
    c.T("SYS", 0.8, [c33, c35, (pin2[0] - 0.1, pin2[1] + 0.15)])   # round end kept out of the RBOOT/VIN2 gap (SW5 to C29, buck)
    # VIN1 side of U5: branch under the buck to vias beside C32
    xr = c.bh("c_bin1", "1")[2] + 0.55
    c.T("SYS", 1.2, [(c33[0] - 0.4, ytop), (xr, ytop), (xr, c32[1] - 0.5)], layer="L4")
    c.V("SYS", xr, c32[1] - 0.5); c.V("SYS", xr, c32[1] + 0.35)
    c.T("SYS", 0.8, [(xr, c32[1] - 0.5), (xr, c32[1] + 0.35)])
    c.T("SYS", 0.8, [(xr, c32[1]), c32, c34, (pin14[0] + 0.1, pin14[1])])


@rev_a_stage
def buck_vcc(c):
    """LM61495 VCC pins 6 (left) and 12 (right) are on opposite sides of the package: via beside each, joined on L3."""
    p6, p12 = c.ch("u_buck", "6"), c.ch("u_buck", "12")
    v6 = (c.bh("u_buck", "6")[0] - 0.45, p6[1]); v12 = (c.bh("u_buck", "12")[2] + 0.45, p12[1])
    c.T("VCC5", 0.2, [p6, v6]); c.T("VCC5", 0.2, [p12, v12])
    c.V("VCC5", *v6); c.V("VCC5", *v12)
    c.T("VCC5", 0.25, [v6, v12], layer="L3")


@rev_a_stage
def buck_fb(c):
    """LM61495 feedback corner, boxed in between the buck, its VCC cap C30 and the charger's C16/SW2 via, where the router
    sometimes found no way in (run 14):
    - R18 (FB bottom) GND pad gets its own via just below it;
    - +5V_BUCK for BIAS (pin 5) and the FB top (R17 pad 1): via inside the package beside pin 5, L4 down to a via beside
      R17, and L3 up to a via in the output trunk next to C39, so the divider senses at the inductor output."""
    g18 = c.ch("r_fbb", "2"); vg = (g18[0], c.bh("r_fbb", "2")[1] - 0.3)
    c.T("GND", 0.3, [g18, vg]); c.V("GND", *vg)
    p5 = c.ah("u_buck", "5"); r5 = c.bh("u_buck", "5")[2]
    vb = (r5 + 0.475, p5[1] + 0.475)
    c.T("+5V_BUCK", 0.2, [p5, (r5 + 0.225, p5[1]), (vb[0], vb[1] - 0.225), vb])
    c.V("+5V_BUCK", *vb)
    r17 = c.ch("r_fbt", "1"); vr = (c.bh("r_fbt", "1")[0] - 0.48, r17[1] - 0.28)
    c.T("+5V_BUCK", 0.2, [r17, vr]); c.V("+5V_BUCK", *vr)
    c.T("+5V_BUCK", 0.2, [vb, (vb[0], vr[1] + (vb[0] - vr[0])), vr], layer="L4")
    q2s = c.ch("q_or", "1"); c39 = c.bh("c_bout4", "1")
    vt = (c39[2] + 0.2, q2s[1] + 0.4 + 0.7)                  # inside the 2.4 mm trunk, between C39 and L2's courtyard
    c.T("+5V_BUCK", 0.2, [vb, (vb[0], vb[1] + 3.55), (vt[0], vb[1] + 3.55 + (vb[0] - vt[0])), vt], layer="L3")
    c.V("+5V_BUCK", *vt)


@stage
def three_v3(c):
    """+3V3_H from the 3V3 inductor (L3 pad 2) into the L5 +3V3_H plane, which ends just above the first LED: the +5V plane
    owns L5 around the inductor, so without this link the radios' supply leaned on router tracks (114 mOhm, run 18).
    2 vias beside the pad, 1.0 mm on L4 west of the LED row, 3 vias into the plane between LED D3 and the header."""
    p = c.ch("l_3v3", "2"); pt = c.bh("l_3v3", "2")[3]
    ys = pt + 0.76
    va, vb = (p[0] - 0.45, ys), (p[0] + 0.45, ys)
    c.T("+3V3_H", 1.0, [(p[0], pt - 0.4), (p[0], ys)])
    c.T("+3V3_H", 0.6, [va, vb])
    c.V("+3V3_H", *va); c.V("+3V3_H", *vb)
    d = c.bh("led0", "4")                                  # LED D3's top-left pad; the plane's tip is above it
    yn, xn = d[3] + 0.58, (d[0] + d[2]) / 2
    for dx in (-0.8, 0, 0.8):
        c.V("+3V3_H", xn + dx, yn)
    c.T("+3V3_H", 0.8, [(xn - 0.8, yn), (xn + 0.8, yn)], layer="L4")
    c.T("+3V3_H", 1.0, [(p[0], ys), (p[0], ys + 0.8), (xn, ys + 0.8 + (p[0] - xn)), (xn, yn)], layer="L4")


@stage
def gnd_ties(c):
    """GND pads the F.Cu pour cannot be trusted to reach: fine-pitch neighbours block fan-out, and one router trace can cut the
    pour into an island (run 15: TPS62A02 U7 pad 1 left as a starved thermal)."""
    # rev B: the 3V3 divider's R20 sits 1 mm below pin 1, so the via goes midway between them
    g = c.ah("u_3v3", "1"); yv = (c.bh("u_3v3", "1")[1] + c.bh("r_3t", "1")[3]) / 2
    c.T("GND", 0.3, [g, (g[0], yv)]); c.V("GND", g[0], yv)
    # U7's input cap C44: its GND pad faces away from U7 pin 1, so give it its own via too (the input loop closes on L2 between
    # the two vias instead of round the pour; round-3 review PC-8)
    g44, b44 = c.ch("c_3in", "2"), c.bh("c_3in", "2")
    c.T("GND", 0.3, [g44, (b44[0] - 0.45, g44[1])]); c.V("GND", b44[0] - 0.45, g44[1])


@rev_a_stage
def bat_pack(c):
    """Widen the BAT link from the charger to R14 pad 4 (battery_path draws the pin stubs and the 0.6 mm neck) and tie C25."""
    r4 = c.bh("r_shunt", "4"); p22 = c.bh("u_chg", "22")
    ym = (c.ch("u_chg", "22")[1] + c.ch("u_chg", "23")[1]) / 2
    # 0.8 mm next to the charger (its PWR_IRQ/PROG pins escape just above), 1.8 mm for the rest of the way into R14 pad 4
    c.T("BAT", 0.8, [(p22[0] - 0.9, ym - 0.1), (p22[0] - 2.7, ym - 0.1)])   # starts clear of the SDRV escape via
    c.T("BAT", 1.8, [(p22[0] - 2.7, ym - 0.1), (r4[2] - 0.5, ym - 0.1)])
    c24, c25 = c.ch("c_bat1", "1"), c.ch("c_bat2", "1")
    c.T("BAT", 0.8, [(c24[0], c.bh("c_bat1", "1")[1] + 0.2), c25])


@stage
def batp_conn(c):
    """J2 pin 1 -> R14 pad 1, over J2 pin 2 (GND)."""
    j2 = c.ch("j_bat", "1"); r1 = c.bh("r_shunt", "1")
    y = c.bh("j_bat", "2")[3] + 0.2 + 0.8
    c.T("BATP_CONN", 1.6, [j2, (j2[0], y), (r1[0] + 0.6, y)])


@rev_a_stage
def buck(c):
    """LM61495 SW pad 16 straight up into L2 pad 1; L2 pad 2 -> output caps and -> ORing FET Q2 source."""
    sw = c.ch("u_buck", "16"); l2a = c.bh("l_buck", "1")
    c.T("/SW5", 1.0, [(sw[0], sw[1] + 1.0), (sw[0], l2a[1] + 0.6)])
    l2b = c.ch("l_buck", "2"); q2s = c.ch("q_or", "1")
    c.T("+5V_BUCK", 2.4, [(l2b[0] - 1.3, q2s[1] + 0.4), (q2s[0], q2s[1] + 0.4)])
    c36, c38 = c.ch("c_bout1", "1"), c.ch("c_bout3", "1")
    c.T("+5V_BUCK", 1.4, [(l2b[0] + 1.1, c36[1]), c36])
    c.T("+5V_BUCK", 1.0, [c36, c38])
    # bootstrap: C29 stands west of pins 3/4. SW runs from pad 16 under the device through the RBOOT/VIN2 gap to C29's SW pad
    # (TI 11.1), CBOOT pin 4 goes straight across to its other pad, and RBOOT (pin 3) is shorted to CBOOT at the package
    # (the router had closed this loop with an 11 mm, two-via detour on L3; round-3 review PC-3)
    cb, cs = c.ch("c_boot", "1"), c.ch("c_boot", "2")
    p3, p4 = c.ah("u_buck", "3"), c.ah("u_buck", "4")
    yg = (c.bh("u_buck", "3")[3] + c.bh("u_buck", "2")[1]) / 2
    c.T("/SW5", 0.3, [(sw[0], yg), (cs[0], yg)])
    c.T("/CB5", 0.25, [p4, cb])
    c.T("/CB5", 0.2, [p3, p4])
    # R16 (EN pull-up from SYS): its old via spot is taken by the charger's top-row escape vias, so tie its SYS pad straight up to
    # C32's SYS pad on F.Cu, threading between R16's EN pad and C7 (run 25 left it unconnected)
    r1_, r2_, c7_, c32_ = c.bh("r_en5", "1"), c.bh("r_en5", "2"), c.bh("c_vac", "2"), c.bh("c_bin1", "1")
    xs = (r2_[2] + c7_[0]) / 2
    c.T("SYS", 0.15, [c.ch("r_en5", "1"), (xs, (r1_[1] + r1_[3]) / 2), (xs, c32_[1] + 0.1)])


@stage
def five_volt(c):
    """ORing FET Q2 drain -> Pi header pins 2 and 4: round the left of pin 1 (J4's odd row blocks a straight path) and
    through the 0.84 mm gap between pins 1 and 3."""
    d = c.bh("q_or", "5"); p1 = c.bh("j_pi", "1"); p2 = c.ch("j_pi", "2"); p4 = c.ch("j_pi", "4"); p3 = c.bh("j_pi", "3")
    y = p1[1] - 0.45 - 0.6                                 # below J4's odd row
    xl = p1[0] - 0.27 - 0.375                              # left of pin 1: a 0.75 mm leg keeps 3.0 mm from mounting hole H3's centre,
    c.T("+5V", 1.2, [(d[0] + 0.4, y), (xl, y)])            # clear of M2.5 top-side hardware (round-3 review PC-7)
    c.T("+5V", 0.75, [(xl, y), (xl, p2[1]), p2])
    # vias just above Q2's drain pad (its mask opening reaches the strip; round-3 review PC-4), tied to the pad by a bar
    yv = d[3] + 0.35
    c.T("+5V", 0.8, [(d[0] + 1.6, d[3] + 0.25), (d[0] + 3.2, d[3] + 0.25)])
    for xv in (d[0] + 1.6, d[0] + 2.4, d[0] + 3.2):
        c.V("+5V", xv, yv)
    xg = (p1[2] + p3[0]) / 2                               # gap between pins 1 and 3
    c.T("+5V", 0.5, [(d[0] + 0.6, d[3] - 0.3), (xg, y + 0.2), (xg, p2[1] - 0.55), p4])
    # feed east to the 3V3 buck (U7, ~1.5 A in) and the L5 +5V region under the LED row. That region cannot reach this end on
    # L5 (the 3V3 buck's own +3V3_H patch cuts it), and the repair joins made it 160 mOhm. 1.7 mm on L4 under the header's odd
    # row, from the strip vias to a 4-via cluster beside C44 (U7's input cap), then F.Cu to C44 and U7 pin 3.
    u3 = c.ah("u_3v3", "3"); c44 = c.ch("c_3in", "1"); c44b = c.bh("c_3in", "1")
    xe, ye = c44b[2] + 0.5, c44b[3] + 0.5
    xm, ym = xe + 0.4, ye + 0.4
    c.T("+5V", 1.7, [(d[0] + 1.6, y), (xm - (y - ym), y), (xm, ym)], layer="L4")   # at the strip line: its edge clears the header's
                                                                                      # odd row on L4; the vias above Q2 sit inside it
    for dx in (0, 0.8):
        for dy in (0, 0.8):
            c.V("+5V", xe + dx, ye + dy)
    c.T("+5V", 0.8, [(xe, ye), (xe + 0.8, ye), (xe + 0.8, ye + 0.8), (xe, ye + 0.8), (xe, ye)])
    c.T("+5V", 0.6, [(xe, ye), c44])
    c.T("+5V", 0.3, [u3, (u3[0], c44b[1])])
    c.T("+5V", 0.3, [c.ch("led0", "6"), (xe + 0.8, ye + 0.8)])   # first LED's VDD: its fan-out spot is taken by the 3V3 link


def geometry(b):
    ctx = Ctx(b)
    for fn in STAGES:
        fn(ctx)
    return ctx


def _net(b, name):
    return b.FindNet(name) or b.FindNet("/" + name.lstrip("/"))


class Existing:
    """What the board already holds, matched with a tolerance: route.py re-adds the pre-routes after the Freerouting import,
    whose coordinates can differ by a micron, and rounding to 0.01 mm then splits 21.315 / 21.3149 -> doubled vias and tracks."""
    TOL = 0.02

    def __init__(self, b):
        self.segs, self.vias = {}, {}
        for t in b.GetTracks():
            net = t.GetNetname().lstrip("/")
            if t.GetClass() == "PCB_VIA":
                self.vias.setdefault(net, []).append((TO(t.GetPosition().x), TO(t.GetPosition().y)))
            else:
                a = (TO(t.GetStart().x), TO(t.GetStart().y)); c = (TO(t.GetEnd().x), TO(t.GetEnd().y))
                self.segs.setdefault((net, t.GetLayer()), []).append((a, c))

    def _same(self, p, q):
        return abs(p[0] - q[0]) <= self.TOL and abs(p[1] - q[1]) <= self.TOL

    def has_seg(self, net, layer, a, c):
        return any((self._same(a, s) and self._same(c, e)) or (self._same(a, e) and self._same(c, s))
                   for s, e in self.segs.get((net.lstrip("/"), layer), []))

    def add_seg(self, net, layer, a, c):
        self.segs.setdefault((net.lstrip("/"), layer), []).append((a, c))

    def has_via(self, net, x, y):
        return any(self._same((x, y), v) for v in self.vias.get(net.lstrip("/"), []))

    def add_via(self, net, x, y):
        self.vias.setdefault(net.lstrip("/"), []).append((x, y))


def add(b):
    """Add the locked trunks and vias. Idempotent: skips segments and vias that already exist."""
    ctx = geometry(b)
    have = Existing(b)
    n = 0
    for net, w, layer, pts in ctx.tracks:
        ni = _net(b, net)
        assert ni is not None, net
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            # the layer is part of the match: the same line on two layers is two tracks
            if (abs(x0 - x1) < 1e-6 and abs(y0 - y1) < 1e-6) or have.has_seg(net, LAYER[layer], (x0, y0), (x1, y1)):
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            t.SetWidth(MM(w)); t.SetNet(ni); t.SetLayer(LAYER[layer]); t.SetLocked(True)
            b.Add(t); have.add_seg(net, LAYER[layer], (x0, y0), (x1, y1)); n += 1
    for net, x, y in ctx.vias:
        if have.has_via(net, x, y):
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y))); v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL))
        v.SetNet(_net(b, net)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetLocked(True)
        b.Add(v); have.add_via(net, x, y); n += 1
    print(f"power copper: {len(ctx.tracks)} trunks, {len(ctx.vias)} vias ({n} items added)")
    return n


def via_keepout_rects(b, margin=0.35):
    """Rectangles (KiCad mm) around the inner-layer trunks: a through via there would cut them."""
    ctx = geometry(b)
    out = []
    for net, w, layer, pts in ctx.tracks:
        if layer == "F":
            continue
        m = w / 2 + margin + VIA_D / 2
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            out.append((min(x0, x1) - m, min(y0, y1) - m, max(x0, x1) + m, max(y0, y1) + m))
    return out


def keepout_rects(b, margin=0.3):
    """Rectangles (KiCad mm) around the F.Cu trunks and all vias: fan-out must not drop other-net vias or stubs there."""
    ctx = geometry(b)
    out = []
    for net, w, layer, pts in ctx.tracks:
        if layer != "F":
            continue
        m = w / 2 + margin
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            out.append((min(x0, x1) - m, min(y0, y1) - m, max(x0, x1) + m, max(y0, y1) + m))
    for net, x, y in ctx.vias:
        m = VIA_D / 2 + margin
        out.append((x - m, y - m, x + m, y + m))
    return out


def placer_boxes(b, to_hat, margin=0.3):
    boxes = []
    for x0, y0, x1, y1 in keepout_rects(b, margin):
        (ax, ay), (bx_, by) = to_hat(x0, y1), to_hat(x1, y0)
        boxes.append((ax, ay, bx_, by))
    return boxes
