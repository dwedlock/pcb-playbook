"""Tests for dangling.py's rule that the sweep never opens a net (cs_probe route 2026-11-14: BB_PS), on a synthetic
board (KiCad's python, no board folder, no DRC):
  1. pad_groups reads two pads joined through a track, a via on the track's side and a bottom-layer track as one group;
  2. apart() moves an item off the board and back, and the connectivity follows it (with the joining track moved off,
     the pads are two groups; back, one again);
  3. trim() cuts a dangling track that carries the join with its body back from its free end to the via on its side
     (the pads stay one group, and the cut is the free end's distance to the via's centre along the track);
  4. a dead-end stub off a pad can go (moved off, the pads are still one group), and trim finds nothing on it to keep.
    python test_dangling.py        (KiCad's python; pcb.py test runs it)"""
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = D = MM = TO = PRJ = None


def setup():
    """A board folder of its own and a stub placement module (pcb.py test runs this with a board's config and scripts
    loaded). Called only when run, never on import."""
    global pcbnew, D, MM, TO, PRJ
    PRJ = tempfile.mkdtemp(prefix="dangling_test_")
    with open(os.path.join(PRJ, "board.py"), "w") as f:
        f.write('NAME = "dangling_test"\n')
    os.environ["PCB_PROJECT"] = PRJ
    os.environ["PCB_LIB"] = "dangling_test"
    for m in ("board_cfg", "dangling", "placement"):
        sys.modules.pop(m, None)
    pl = types.ModuleType("placement")
    pl.H = 40.0
    sys.modules.update(placement=pl)
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import dangling as _D
    pcbnew, D, MM, TO = _pcbnew, _D, _pcbnew.FromMM, _pcbnew.ToMM


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    if b.FindNet(name) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    return b.FindNet(name)


def pad(b, ref, x, y, netname, bottom=False):
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    p = pcbnew.PAD(fp)
    p.SetNumber("1")
    p.SetShape(pcbnew.PAD_SHAPE_RECT)
    p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    if bottom:
        ls = pcbnew.LSET()
        ls.AddLayer(pcbnew.B_Cu)
        ls.AddLayer(pcbnew.B_Mask)
        p.SetLayerSet(ls)
    else:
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


def board():
    """Pad A (top) at (10, 10) and pad B (bottom) at (25, 10.19). A top track from A runs 0.3 mm past the via at
    (20, 10.19), whose disc touches the track's side (0.19 mm off its centre line, as the A* finish placed BB_PS's), so
    the track's end at x 20.3 is free; a bottom track joins the via to B."""
    b = pcbnew.NewBoard(os.path.join(PRJ, "t.kicad_pcb"))
    pad(b, "A", 10, 10, "N")
    pad(b, "B", 25, 10.19, "N", bottom=True)
    t = track(b, 10, 10, 20.3, 10, "N", pcbnew.F_Cu)
    via(b, 20, 10.19, "N")
    track(b, 20, 10.19, 25, 10.19, "N", pcbnew.B_Cu)
    return b, t


def test_groups_and_apart():
    b, t = board()
    check(D.pad_groups(b, {"N"}) == {"N": 1}, f"1: the two pads are one group ({D.pad_groups(b, {'N'})})")
    D.apart(t)
    g = D.pad_groups(b, {"N"})
    check(g == {"N": 2}, f"2: with the joining track moved off the board, two groups ({g})")
    D.apart(t, back=True)
    g = D.pad_groups(b, {"N"})
    check(g == {"N": 1} and TO(t.GetStart().x) == 10 and abs(TO(t.GetEnd().x) - 20.3) < 1e-6,
          f"2: moved back to where it was, one group again ({g}; {TO(t.GetStart().x)} to {TO(t.GetEnd().x)})")


def test_trim():
    b, t = board()
    cut = D.trim(b, t, "N", 1)
    ok = cut is not None and abs(cut[0][0] - 20.0) < 1e-3 and abs(cut[0][1] - 10.0) < 1e-3 and abs(cut[1] - 0.3) < 1e-3
    check(ok, f"3: the track is cut back from x 20.3 to the via's centre line at x 20, 0.3 mm ({cut})")
    check(D.pad_groups(b, {"N"}) == {"N": 1} and abs(TO(t.GetEnd().x) - 20.0) < 1e-3 and TO(t.GetStart().x) == 10,
          f"3: the pads are still one group and the joined end is untouched (end x {TO(t.GetEnd().x)})")


def test_stub():
    b, _t = board()
    s = track(b, 10, 10, 8, 10, "N", pcbnew.F_Cu)
    D.apart(s)
    g = D.pad_groups(b, {"N"})
    check(g == {"N": 1}, f"4: a dead-end stub off pad A moved off: still one group, so it can go ({g})")
    D.apart(s, back=True)
    check(D.trim(b, s, "N", 1) is None, "4: trim finds no copper along the stub to cut back to")


if __name__ == "__main__":
    setup()
    test_groups_and_apart()
    test_trim()
    test_stub()
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_dangling")
    sys.exit(1 if FAILS else 0)
