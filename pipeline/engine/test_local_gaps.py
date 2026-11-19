"""Tests that the arrays step's local check keeps the gaps the exact check keeps: power_links.local_violations and
power_patch.exact_violations both read power_patch.gap_to (cs_probe 2026-11-15: the local check kept the class
clearance alone, laid a 0.8 mm via 0.219 mm from a pad its net keeps 0.25 mm from, and the pours step's DRC pass took
the via off again). A synthetic board, with one class clearance and the voltage spacing patched in, so the board this
runs under does not matter (KiCad's python; pcb.py test runs it):
  1. with no voltage spacing between the two nets, a via 0.22 mm from the other net's pad passes both checks;
  2. with a 0.25 mm pad gap between them the same via fails both, and passes both at 0.30 mm; a track end the same;
  3. tented vias are masked copper: via to via keeps the class clearance; open vias keep the pad gap, in both checks;
  4. at a part with pads on both nets a track may come as close as the part's own pin gap, in both checks;
  5. a pad's own clearance (a fiducial's 0.6 mm) counts in both checks;
  6. over a sweep of gaps (0.10 to 0.40 mm) the two checks agree for a via and a track against a pad, a via and a track,
     with no voltage spacing, with tented vias and with open vias.
    python test_local_gaps.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = PP = PLK = MM = None
GAPS = {}                    # (frozenset of two nets, kind) -> mm: the voltage spacing of this test
TENT = [True]
A, B = "T_A", "T_B"          # the new copper's net and the other net


def setup():
    """Called only when run, never on import (test_netnames imports every engine script)."""
    global pcbnew, PP, PLK, MM
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import power_patch as _PP
    import power_links as _PLK
    pcbnew, PP, PLK, MM = _pcbnew, _PP, _PLK, _pcbnew.FromMM
    PP._RULES.clear()
    PP._RULES.update(hole_to_hole=0.25, hole_clearance=0.2, classes={"Default": 0.15}, patterns=[], cross=[])
    PP.pair_clearance = lambda a, b, vs=True: 0.15
    PP.vspace = lambda a, b, kind="outer": GAPS.get((frozenset((a, b)), kind), 0.0)
    PP.vias_tented = lambda b: TENT[0]


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    if b.FindNet(name) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    return b.FindNet(name)


def part(b, ref, pads):
    """A footprint with square 0.4 mm SMD pads [(number, x, y, net or None, own clearance mm or None)]."""
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(MM(pads[0][1]), MM(pads[0][2])))
    for num, x, y, netname, own in pads:
        p = pcbnew.PAD(fp)
        p.SetNumber(num)
        p.SetShape(pcbnew.PAD_SHAPE_RECT)
        p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        p.SetLayerSet(p.SMDMask())
        p.SetSize(pcbnew.VECTOR2I(MM(0.4), MM(0.4)))
        p.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        if netname:
            p.SetNet(net(b, netname))
        if own:
            p.SetLocalClearance(MM(own))
        fp.Add(p)
    b.Add(fp)
    return fp


def via(b, x, y, netname, d=0.8, drill=0.4, add=False):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(d))
    v.SetDrill(MM(drill))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net(b, netname))
    if add:
        b.Add(v)
    return v


def track(b, x0, y0, x1, y1, netname, w=0.2, add=False):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    t.SetWidth(MM(w))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(net(b, netname))
    if add:
        b.Add(t)
    return t


# the fixtures, one row each (y mm), and the x of the edge that faces the new copper
ROWS = {"pad": (10.0, 10.2), "via": (20.0, 10.3), "track": (30.0, 10.1), "part": (40.0, 10.2), "fid": (50.0, 10.2)}


def board(tmp):
    b = pcbnew.NewBoard(os.path.join(tmp, "lg.kicad_pcb"))
    part(b, "D1", [("1", 10.0, ROWS["pad"][0], B, None)])                 # one pad: no pin gap of its own
    via(b, 10.0, ROWS["via"][0], B, 0.6, 0.3, add=True)
    track(b, 8.0, ROWS["track"][0], 10.0, ROWS["track"][0], B, add=True)
    part(b, "U1", [("1", 10.0, ROWS["part"][0], B, None), ("2", 10.0, ROWS["part"][0] + 0.6, A, None)])   # 0.2 mm pin gap
    part(b, "FID1", [("1", 10.0, ROWS["fid"][0], None, 0.6)])             # no net, its own 0.6 mm clearance
    return b


def new(b, kind, row, gap):
    """A new via (0.8 mm) or track end (0.2 mm wide) of net A, `gap` mm from the fixture of `row`."""
    y, edge = ROWS[row]
    if kind == "via":
        return via(b, edge + gap + 0.4, y, A)
    return track(b, edge + gap + 0.1, y, edge + gap + 2.1, y, A)


def both(b, it):
    """(the exact check flags a clearance, the local check flags one) for the new item `it`."""
    PP._PG.clear()
    pads = [(p, PP.NN.bare(p.GetNetname())) for fp in b.GetFootprints() for p in fp.Pads()]
    tracks = [(t, PP.NN.bare(t.GetNetname())) for t in b.GetTracks()]
    ex = [m for m in PP.exact_violations(b, [it], A, keep=[]) if " within " in m and "hole" not in m]
    lo = [m for m in PLK.local_violations(b, [it], A, (pads, tracks), []) if m.startswith("clearance to")]
    return bool(ex), bool(lo)


def rules(pad_gap, tented=True):
    GAPS.clear()
    if pad_gap:
        GAPS[(frozenset((A, B)), "pad")] = pad_gap
    TENT[0] = tented


def test(tmp):
    b = board(tmp)
    rules(0)
    check(both(b, new(b, "via", "pad", 0.22)) == (False, False),
          "no voltage spacing: a via 0.22 mm from the other net's pad passes both checks (0.17 mm asked)")
    rules(0.25)
    check(both(b, new(b, "via", "pad", 0.22)) == (True, True),
          "a 0.25 mm pad gap: the same via fails both checks (cs_probe's via, 0.219 mm from D4's ground pad)")
    check(both(b, new(b, "via", "pad", 0.30)) == (False, False), "and passes both at 0.30 mm")
    check(both(b, new(b, "track", "pad", 0.22)) == (True, True) and both(b, new(b, "track", "pad", 0.30)) == (False, False),
          "a track end beside the pad: fails both at 0.22 mm, passes both at 0.30 mm")
    check(both(b, new(b, "via", "via", 0.22)) == (False, False) and both(b, new(b, "via", "track", 0.22)) == (False, False),
          "tented vias: via to via and via to track keep the class clearance (0.22 mm passes both)")
    rules(0.25, tented=False)
    check(both(b, new(b, "via", "via", 0.22)) == (True, True) and both(b, new(b, "via", "track", 0.22)) == (True, True)
          and both(b, new(b, "track", "via", 0.22)) == (True, True),
          "open vias: a via at either end keeps the pad gap (0.22 mm fails both)")
    check(both(b, new(b, "track", "track", 0.22)) == (False, False),
          "open vias: track to track is masked copper still (0.22 mm passes both)")
    rules(0.25)
    check(both(b, new(b, "track", "part", 0.22)) == (False, False) and both(b, new(b, "track", "part", 0.19)) == (True, True),
          "at a part with pads on both nets 0.2 mm apart: 0.22 mm passes both, 0.19 mm fails both")
    check(both(b, new(b, "via", "fid", 0.50)) == (True, True) and both(b, new(b, "via", "fid", 0.65)) == (False, False),
          "a pad's own 0.6 mm clearance: 0.50 mm fails both, 0.65 mm passes both")
    for label, gap, tented in (("no voltage spacing", 0, True), ("a 0.25 mm pad gap, tented vias", 0.25, True),
                               ("a 0.25 mm pad gap, open vias", 0.25, False)):
        rules(gap, tented)
        diff, first = [], {}
        for kind in ("via", "track"):
            for row in ("pad", "via", "track", "part", "fid"):
                for k in range(10, 71):
                    e, lo = both(b, new(b, kind, row, k / 100))
                    if e != lo:
                        diff.append((kind, row, k / 100, e, lo))
                    if not e and (kind, row) not in first:
                        first[(kind, row)] = k / 100
        check(not diff, f"{label}: the two checks agree at every gap from 0.10 to 0.70 mm, 10 pairs of copper "
                        f"({len(diff)} differ{': ' + str(diff[:3]) if diff else ''})")
        want = 0.27 if gap else 0.17
        check(first.get(("via", "pad")) in (want, round(want + 0.01, 2)),
              f"{label}: a via first passes beside the other net's pad at {first.get(('via', 'pad'))} mm ({want} asked)")


if __name__ == "__main__":
    setup()
    test(tempfile.mkdtemp(prefix="local_gaps_test_"))
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_local_gaps")
    sys.exit(1 if FAILS else 0)
