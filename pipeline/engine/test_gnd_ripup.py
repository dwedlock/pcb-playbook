"""Tests for gnd_ripup.py's fallbacks for a ground piece whose own fill holds no clean via spot (cs_probe route 8,
2026-11-14: C49.2), on a synthetic 4-layer board (KiCad's python, the board's environment from pcb.py test):
  1. _seg_seg measures segment to segment (0 where they cross) and _shadow grows a via on every layer, a track only on
     its own;
  2. grown_spots finds a spot where a movable routing via cuts the pad's fill (the fill as it would be once that via is
     taken up), names that via as its only victim, and the spot passes the exact check with the via moved off;
  3. a movable via outside the fixed copper that walls the pad in gives no spot: its room never joins the pad's fill;
  4. stub_spots lays its pad-to-via tracks on the pad's rays (H, V, 45 degrees) only, its vias clear the pad by
     VIA_PAD_GAP, and a movable via beside a track's path (clear of the track's own via) is named as the victim.
    python test_gnd_ripup.py        (KiCad's python; pcb.py test runs it)"""
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = GR = GP = RF = MM = TO = None


def setup():
    global pcbnew, GR, GP, RF, MM, TO
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import gnd_ripup as _GR
    import gnd_pour as _GP
    import route_finish as _RF
    pcbnew, GR, GP, RF, MM, TO = _pcbnew, _GR, _GP, _RF, _pcbnew.FromMM, _pcbnew.ToMM


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    if b.FindNet(name) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    return b.FindNet(name)


def pad(b, ref, x, y, netname, size=0.5):
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    p = pcbnew.PAD(fp)
    p.SetNumber("2")
    p.SetShape(pcbnew.PAD_SHAPE_RECT)
    p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    p.SetLayerSet(p.SMDMask())
    p.SetSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    p.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    p.SetNet(net(b, netname))
    fp.Add(p)
    b.Add(fp)
    return p


def track(b, x0, y0, x1, y1, netname, layer, w=0.15):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    t.SetWidth(MM(w))
    t.SetLayer(layer)
    t.SetNet(net(b, netname))
    b.Add(t)
    return t


def via(b, x, y, netname, d=0.35):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(d))
    v.SetDrill(MM(0.2))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net(b, netname))
    b.Add(v)
    return v


def zone(b, layer, netname="GND"):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(net(b, netname))
    z.SetLocalClearance(MM(0.2))
    z.SetMinThickness(MM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((0, 0), (10, 0), (10, 10), (0, 10)):
        o.Append(MM(x), MM(y))
    b.Add(z)
    return z


def board(tmp, sig_at):
    """GND pours on F.Cu, In1 (the plane) and B.Cu over 10 x 10 mm; the main group is pad M1 at (1, 1) with a via at
    (2, 2); C1.2 at (5, 5) is walled in on F.Cu by a closed square of FIX track (half-size 1.0 mm, frozen: it is in the
    gate B copy too); a movable SIG via at sig_at. Returns (board, gate B copy, the SIG via)."""
    path = os.path.join(tmp, "r.kicad_pcb")
    b = pcbnew.NewBoard(path)
    b.SetCopperLayerCount(4)
    pad(b, "M1", 1, 1, "GND", 0.8)
    via(b, 2, 2, "GND")
    track(b, 1, 1, 2, 2, "GND", pcbnew.F_Cu, 0.25)
    pad(b, "C1", 5, 5, "GND")
    for (x0, y0), (x1, y1) in (((4, 4), (6, 4)), ((6, 4), (6, 6)), ((6, 6), (4, 6)), ((4, 6), (4, 4))):
        track(b, x0, y0, x1, y1, "FIX", pcbnew.F_Cu)
    pcbnew.SaveBoard(path, b)
    gate_b = pcbnew.LoadBoard(path)                 # the FIX square and the main group's copper are gate B's
    sig = via(b, sig_at[0], sig_at[1], "SIG")
    for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.B_Cu):
        zone(b, layer)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    return b, gate_b, sig


def piece(b):
    gs = GP.groups(b, "GND")
    idx = GP.pad_index(b, "GND")
    g = next((g for g in gs[1:] if "C1.2" in GP.piece_pads(g, idx)), None)
    return gs, g


def test_helpers():
    check(GR._seg_seg(0, 0, 2, 2, 0, 2, 2, 0) == 0.0, "1: crossing segments are 0 apart")
    check(abs(GR._seg_seg(0, 0, 2, 0, 0, 1, 2, 1) - 1.0) < 1e-9, "1: parallel segments 1 mm apart measure 1 mm")
    b = pcbnew.NewBoard(os.path.join(tempfile.mkdtemp(), "h.kicad_pcb"))
    b.SetCopperLayerCount(4)
    v = via(b, 5, 5, "SIG")
    t = track(b, 0, 0, 1, 0, "SIG", pcbnew.In2_Cu)
    ok_v = all(GR._shadow(v, lay, 0.2).OutlineCount() for lay in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.B_Cu))
    check(ok_v, "1: a via's shadow is on every layer")
    check(GR._shadow(t, pcbnew.In2_Cu, 0.2).OutlineCount() == 1 and GR._shadow(t, pcbnew.F_Cu, 0.2).OutlineCount() == 0,
          "1: a track's shadow is on its own layer only")


def test_grown(tmp):
    b, gate_b, sig = board(tmp, (5.55, 5.0))
    gs, g = piece(b)
    check(g is not None, "2: C1.2 is a piece apart from the main group (walled in by FIX)")
    if g is None:
        return
    c = GR.grown_spots(b, "GND", g, gs[0], gate_b)
    sx, sy = TO(sig.GetPosition().x), TO(sig.GetPosition().y)
    mine = [k for k in c if {x[1] for x in k[10]} == {"SIG"} and math.hypot(k[5] - sx, k[6] - sy) < 0.5]
    check(bool(mine), f"2: a grown spot beside the SIG via names it as the only victim ({len(c)} spot(s))")
    clean = [k for k in mine if GR.exact_ok(b, "GND", k[5], k[6], k[7], k[8], set(k[10]))]
    check(bool(clean), f"2: one of them is clean with the SIG via moved off ({len(clean)} of {len(mine)})")
    tmp2 = tempfile.mkdtemp(prefix="gnd_ripup_test_")
    b2, gate_b2, _ = board(tmp2, (7.5, 5.0))
    gs2, g2 = piece(b2)
    c2 = GR.grown_spots(b2, "GND", g2, gs2[0], gate_b2) if g2 is not None else []
    check(g2 is not None and not c2, f"3: a SIG via outside the FIX square gives no spot ({len(c2)})")


def test_stub(tmp):
    """The SIG via sits 0.45 mm beside the 45-degree ray, 0.2 mm out from C1's centre: a track out along that ray
    passes it, while the ray's vias (0.6 mm out and beyond) stay clear of it and of its clearance hole in the plane."""
    b, gate_b, sig = board(tmp, (5.46, 4.82))
    gs, g = piece(b)
    if g is None:
        check(False, "4: C1.2 is a piece apart")
        return
    c = GR.stub_spots(b, "GND", g, gs[0], gate_b)
    rays, gaps = set(), []
    for k in c:
        lay, x0, y0, w = k[11]
        a = math.degrees(math.atan2(k[6] - y0, k[5] - x0)) % 360
        rays.add(round(a / 45) * 45 % 360 if abs(a - round(a / 45) * 45) < 1e-6 else None)
        ddx, ddy = max(abs(k[5] - x0) - 0.25, 0.0), max(abs(k[6] - y0) - 0.25, 0.0)
        gaps.append(math.hypot(ddx, ddy) - k[7] / 2)            # via edge to the 0.5 mm square pad's nearest point
    check(c and None not in rays, f"4: every pad-to-via track runs H, V or at 45 degrees ({len(c)} spot(s), rays "
          f"{sorted(r for r in rays if r is not None)})")
    check(c and min(gaps) >= GR.VIA_PAD_GAP - 1e-6, f"4: every stub via clears the pad by VIA_PAD_GAP "
          f"(closest {min(gaps) if gaps else 0:.3f} mm)")
    check(not any(x[1] == "FIX" for k in c for x in k[10]), "4: no spot names the frozen FIX copper as a victim")
    sx, sy = TO(sig.GetPosition().x), TO(sig.GetPosition().y)
    diag = [k for k in c if abs((k[5] - 5.0) - (k[6] - 5.0)) < 1e-6 and k[5] > 5]
    named = [k for k in diag if {x[1] for x in k[10]} == {"SIG"} and math.hypot(k[5] - sx, k[6] - sy) > 0.57]
    check(bool(named), f"4: the 45-degree ray's spots name the SIG via beside their track as the victim "
          f"({len(named)} of {len(diag)})")


if __name__ == "__main__":
    setup()
    RF.set_dirs()
    tmp = tempfile.mkdtemp(prefix="gnd_ripup_test_")
    test_helpers()
    test_grown(tmp)
    test_stub(tempfile.mkdtemp(prefix="gnd_ripup_test_"))
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_gnd_ripup")
    sys.exit(1 if FAILS else 0)
