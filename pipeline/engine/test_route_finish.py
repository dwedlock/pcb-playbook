"""Tests for route_finish.py's floating pieces (cs_probe route 8, 2026-11-14: PT_DVDT's L7 run, cut off its vias by
zone_clear, held the A* at its ends), on a synthetic board (KiCad's python, the board's environment from pcb.py test):
  1. floating() names the piece an open pair ends on when it holds no pad and no zone: a top track that ends on the
     end of a bottom track of another piece (no via there) is floating, the bottom track (joined to a pad) is not;
  2. an end on a pad, a piece with copper of the frozen gate B copy, and a piece touching a zone of its net are not;
  3. drop_floating() takes the floating piece out of the board on disk and leaves the rest.
    python test_route_finish.py        (KiCad's python; pcb.py test runs it)"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = RF = MM = None


def setup():
    global pcbnew, RF, MM
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import route_finish as _RF
    pcbnew, RF, MM = _pcbnew, _RF, _pcbnew.FromMM


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    if b.FindNet(name) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    return b.FindNet(name)


def pad(b, ref, x, y, netname):
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    p = pcbnew.PAD(fp)
    p.SetNumber("1")
    p.SetShape(pcbnew.PAD_SHAPE_RECT)
    p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    p.SetLayerSet(p.SMDMask())
    p.SetSize(pcbnew.VECTOR2I(MM(1.0), MM(1.0)))
    p.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    p.SetNet(net(b, netname))
    fp.Add(p)
    b.Add(fp)
    return p


def track(b, x0, y0, x1, y1, netname, layer, w=0.127):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    t.SetWidth(MM(w))
    t.SetLayer(layer)
    t.SetNet(net(b, netname))
    b.Add(t)
    return t


def via(b, x, y, netname):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(0.35))
    v.SetDrill(MM(0.2))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net(b, netname))
    b.Add(v)
    return v


def board(path):
    """Pads A (10, 10) and B (20, 10). A's piece: a top track to a via at (13, 10) and a bottom track on to (15, 10). The
    floating piece: a top track from (15, 10) to (17, 10) and on to (17, 12), no via at (15, 10). B on its own."""
    b = pcbnew.NewBoard(path)
    pad(b, "A", 10, 10, "N")
    pad(b, "B", 20, 10, "N")
    track(b, 10, 10, 13, 10, "N", pcbnew.F_Cu)
    via(b, 13, 10, "N")
    bot = track(b, 13, 10, 15, 10, "N", pcbnew.B_Cu)
    f1 = track(b, 15, 10, 17, 10, "N", pcbnew.F_Cu)
    f2 = track(b, 17, 10, 17, 12, "N", pcbnew.F_Cu)
    b.BuildConnectivity()
    return b, bot, f1, f2


def zone(b, netname, x0, y0, x1, y1):
    z = pcbnew.ZONE(b)
    z.SetLayer(pcbnew.F_Cu)
    z.SetNet(net(b, netname))
    o = z.Outline()
    o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(MM(x), MM(y))
    b.Add(z)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    return z


TOP = "Track [N] on F.Cu, length 2.0000 mm"
BOT = "Track [N] on B.Cu, length 2.0000 mm"


def uu(*ts):
    return {t.m_Uuid.AsString() for t in ts}


def test_floating(tmp):
    b, bot, f1, f2 = board(os.path.join(tmp, "f.kicad_pcb"))
    got = RF.floating(b, "N", (15.0, 10.0, TOP), set(), set())
    check(got == uu(f1, f2), f"1: the top piece ending on the bottom track's end is floating ({len(got)} item(s))")
    got = RF.floating(b, "N", (15.0, 10.0, BOT), set(), set())
    check(got == set(), f"1: the bottom track there is joined to pad A, so not floating ({len(got)} item(s))")
    check(RF.floating(b, "N", (20.0, 10.0, "Pad 1 [N] of B on F.Cu"), set(), set()) == set(), "2: a pad end: nothing")
    check(RF.floating(b, "N", (15.0, 10.0, TOP), {RF.ckey(f2)}, set()) == set(),
          "2: a piece with copper of the frozen gate B copy stays")
    zone(b, "N", 16.5, 11.5, 18.0, 13.0)
    got = RF.floating(b, "N", (15.0, 10.0, TOP), set(), set())
    check(got == set(), f"2: with a zone of its net under its far end, the piece stays ({len(got)} item(s))")


def test_drop(tmp):
    path = os.path.join(tmp, "d.kicad_pcb")
    b, bot, f1, f2 = board(path)
    keep = uu(*[t for t in b.GetTracks()]) - uu(f1, f2)
    pcbnew.SaveBoard(path, b)
    RF.PCB = path
    gate_b = pcbnew.NewBoard(os.path.join(tmp, "g.kicad_pcb"))
    left = [("N", ((15.0, 10.0, TOP), (20.0, 10.0, "Pad 1 [N] of B on F.Cu")))]
    n = RF.drop_floating(left, gate_b)
    b2 = pcbnew.LoadBoard(path)
    now = {t.m_Uuid.AsString() for t in b2.GetTracks()}
    check(n == 2 and now == keep, f"3: the two floating tracks went, the rest stayed ({n} taken; {len(now)} of "
          f"{len(keep)} kept)")


if __name__ == "__main__":
    setup()
    tmp = tempfile.mkdtemp(prefix="route_finish_test_")
    test_floating(tmp)
    test_drop(tmp)
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_route_finish")
    sys.exit(1 if FAILS else 0)
