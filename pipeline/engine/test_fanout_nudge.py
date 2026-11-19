"""Tests for the gate A fan-out's nudge and escape check (fanout_ic.py; the owner 2026-11-04: "All ICs can be routed ontop, it
might just need some of the supporting components nudged outward"), on a synthetic board (KiCad's python, no board
folder):
  1. a 0.4 mm pitch QFN with a decap whose pads sit on its second via row: without the nudge some pins find no via
     spot; nudge() moves the cap straight out by less than 1 mm and then every pin fans out;
  2. the cap never lands on a planned via (pad_clash is empty after the nudge) and moves along the side's outward axis;
  3. escape_check: a pin that leaves on the top layer (no via of its own) passes with its lane clear, and fails when
     another net's pad sits on its lane;
  4. a supply-pin fan-out via never sits in a same-net pad (no via-in-pad).
    python test_fanout_nudge.py        (KiCad's python; pcb.py test runs it)"""
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = F = MM = PRJ = None


def setup():
    """A board folder of its own, and none of a board's modules (pcb.py test runs this with a board's config and
    scripts loaded: board_cfg, placement, design). Called only when run, never on import (test_netnames imports every
    engine script, and a stub here broke its board test)."""
    global pcbnew, F, MM, PRJ
    PRJ = tempfile.mkdtemp(prefix="fanout_test_")
    with open(os.path.join(PRJ, "board.py"), "w") as f:
        f.write('NAME = "fanout_test"\nFANOUT_SKIP_NETS = ["LANE*"]\nSIGNAL_VIA = (0.35, 0.2)\n')
    os.environ["PCB_PROJECT"] = PRJ
    os.environ["PCB_LIB"] = "fanout_test"
    for m in ("board_cfg", "fanout_ic", "vias", "placement", "design", "power_paths"):
        sys.modules.pop(m, None)
    pl, ds, pp = types.ModuleType("placement"), types.ModuleType("design"), types.ModuleType("power_paths")
    pl.NETCLASSES, pl.ANCHOR, pl.PIN_LIMIT, ds.ROLE, pp.PATHS = {}, {}, 1.5, {}, []
    sys.modules.update(placement=pl, design=ds, power_paths=pp)
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import fanout_ic as _F
    pcbnew, F, MM = _pcbnew, _F, _pcbnew.FromMM


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    ni = b.FindNet(name)
    if ni is None:
        ni = pcbnew.NETINFO_ITEM(b, name)
        b.Add(ni)
    return b.FindNet(name)


def pad(fp, b, num, x, y, w, h, netname, rot=0):
    p = pcbnew.PAD(fp)
    p.SetNumber(num)
    p.SetShape(pcbnew.PAD_SHAPE_RECT)
    p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    p.SetLayerSet(p.SMDMask())
    p.SetSize(pcbnew.VECTOR2I(MM(w), MM(h)))
    p.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    if rot:
        p.SetOrientationDegrees(rot)
    if netname:
        p.SetNet(net(b, netname))
    fp.Add(p)
    return p


def courtyard(fp, x0, y0, x1, y1):
    s = pcbnew.PCB_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    s.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    s.SetLayer(pcbnew.F_CrtYd)
    s.SetWidth(MM(0.05))
    fp.Add(s)


def edge(b, x0, y0, x1, y1):
    for a, c in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        s.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        b.Add(s)


def qfn(b, cx, cy, n=10, pitch=0.4, lane_pin=None):
    """A square QFN at (cx, cy): n pins a side at `pitch`, 0.8 x 0.2 mm pads 2.4 mm from the centre, an exposed GND
    pad; pin k on net S<k> (lane_pin's net is LANE1: it leaves on the top layer, no via)."""
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference("U1")
    fp.SetPosition(pcbnew.VECTOR2I(MM(cx), MM(cy)))
    b.Add(fp)
    k = 1
    half = (n - 1) * pitch / 2
    for side in range(4):
        for i in range(n):
            t = -half + i * pitch
            x, y, w, h = {0: (cx + t, cy + 2.4, 0.2, 0.8), 1: (cx + 2.4, cy - t, 0.8, 0.2),
                          2: (cx - t, cy - 2.4, 0.2, 0.8), 3: (cx - 2.4, cy + t, 0.8, 0.2)}[side]
            pad(fp, b, str(k), x, y, w, h, "LANE1" if k == lane_pin else f"S{k}")
            k += 1
    pad(fp, b, str(k), cx, cy, 2.6, 2.6, "GND")
    courtyard(fp, cx - 3.0, cy - 3.0, cx + 3.0, cy + 3.0)
    return fp


def chip(b, ref, cx, cy, n1, n2, vertical=False):
    """An 0402 chip at (cx, cy): pads 0.56 x 0.62 mm, 0.96 mm apart (along x, or y when vertical)."""
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(MM(cx), MM(cy)))
    b.Add(fp)
    if vertical:
        pad(fp, b, "1", cx, cy - 0.48, 0.62, 0.56, n1)
        pad(fp, b, "2", cx, cy + 0.48, 0.62, 0.56, n2)
        courtyard(fp, cx - 0.5, cy - 0.95, cx + 0.5, cy + 0.95)
    else:
        pad(fp, b, "1", cx - 0.48, cy, 0.56, 0.62, n1)
        pad(fp, b, "2", cx + 0.48, cy, 0.56, 0.62, n2)
        courtyard(fp, cx - 0.95, cy - 0.5, cx + 0.95, cy + 0.5)
    fp.BuildCourtyardCaches()
    return fp


def far_ends(b, nets):
    """A connector far away carrying every signal net, so each pin has somewhere to go (the fan-out wants a via)."""
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference("J1")
    fp.SetPosition(pcbnew.VECTOR2I(MM(10), MM(40)))
    b.Add(fp)
    for i, n in enumerate(nets):
        pad(fp, b, str(i + 1), 2 + 0.6 * (i % 40), 40 + 2 * (i // 40), 0.3, 1.0, n)
    courtyard(fp, 1, 39, 27, 47)


def board(cap_y, lane_pin=None, blocker=False):
    b = pcbnew.NewBoard(os.path.join(PRJ, "t.kicad_pcb"))
    edge(b, 0, 0, 30, 50)
    ic = qfn(b, 15, 15, lane_pin=lane_pin)
    far_ends(b, [f"S{k}" for k in range(1, 41)] + ["LANE1"])
    # the cap above the south row (KiCad y down: the row at y 17.4, pad end 17.8): cap_y 18.9 puts its pads on row 1
    c = chip(b, "C1", 15.0, cap_y, "S3", "GND")
    if blocker:                                        # another net's pad on LANE1's lane, just past the pad end
        chip(b, "R1", 17.4 + 0.6, 15.0 + 0.0, "S30", "S31")
    return b, ic, c


def test_nudge():
    b, ic, cap = board(18.9)
    P0 = F.Planner(b)
    rows0 = P0.fan(ic)
    stuck0 = [r for r in rows0 if not r["ok"]]
    check(len(stuck0) > 0, f"with the cap on via row 1, {len(stuck0)} pin(s) find no spot")

    b, ic, cap = board(18.9)
    P = F.Planner(b)
    y0 = cap.GetPosition().y
    ring = F.ring_parts(ic, b.GetFootprints())
    check([f.GetReference() for f in ring] == ["C1"], f"ring parts: {[f.GetReference() for f in ring]}")
    log = []
    moved = F.nudge(P, ic, ring, None, F.board_fits(b), F.board_move, log)
    dy = pcbnew.ToMM(cap.GetPosition().y - y0)
    check("C1" in moved and 0 < dy < 1.0 and abs(pcbnew.ToMM(cap.GetPosition().x) - 15.0) < 0.7,
          f"the cap moves straight out (+y, away from the IC) by {dy:.2f} mm: {moved}")
    rows = P.fan(ic)
    check(all(r["ok"] for r in rows), f"after the nudge every pin fans out ({sum(r['ok'] for r in rows)} of {len(rows)})")
    check(not P.pad_clash(cap), "the moved cap sits clear of every planned via and stub")
    check(not log, f"no part left without a spot ({log})")


def test_escape():
    b, ic, cap = board(19.6, lane_pin=16)
    P = F.Planner(b)
    rows = P.fan(ic)
    bad, n = F.escape_check(P, b, rows)
    check(not bad and n["lane"] >= 1, f"LANE1 leaves by its lane, nothing in the way ({n})")
    b, ic, cap = board(19.6, lane_pin=16, blocker=True)
    P = F.Planner(b)
    rows = P.fan(ic)
    bad, n = F.escape_check(P, b, rows)
    check(any(x["net"] == "LANE1" and "lane is blocked by R1" in x["why"] for x in bad),
          f"another net's pad on LANE1's lane is reported: {[x['why'] for x in bad]}")


def test_no_via_in_pad():
    b, ic, cap = board(19.6)
    # a same-net pad right where pin 3's row-0 via would go
    chip(b, "R2", 14.6 - 0.48 + 0.48, 18.08, "S3", "S40")
    P = F.Planner(b)
    rows = P.fan(ic)
    r2 = next(f for f in b.GetFootprints() if f.GetReference() == "R2")
    inpad = [v for v in P.vias if v[2] == "S3" and any(
        p.GetEffectiveShape(pcbnew.F_Cu).Collide(pcbnew.SHAPE_CIRCLE(pcbnew.VECTOR2I(MM(v[0]), MM(v[1])), MM(0.175)), 0)
        for p in r2.Pads())]
    check(not inpad, f"no fan-out via inside a same-net pad ({inpad})")


if __name__ == "__main__":
    setup()
    test_nudge()
    test_escape()
    test_no_via_in_pad()
    print(f"{len(FAILS)} failed" if FAILS else "all passed")
    sys.exit(1 if FAILS else 0)
