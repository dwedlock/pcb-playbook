"""Tests for the leads of a via array (power_links.place_array; cs_probe 2026-11-15: USB-C OUT's A9/B4 pad sits between
a ground pad 0.2 mm away and a CC pad 0.25 mm away, so two of its three vias stood on the one line from the pad that
keeps both gaps, each with a lead from the same point of the pad along that line; the power gate read the two 0.4 mm
leads as one 4.95 mm run at the current of the pad's end, +55 C). A synthetic part with such a pad, the spacing rules
patched in (KiCad's python; pcb.py test runs it):
  1. the array lays its three vias, two of them on one line from the pad;
  2. the lead to the nearer of the two starts on the pad; the lead to the further one starts at the nearer via;
  3. no two leads lie along one line over the same stretch, and every via has a lead that ends on it;
  4. every via and lead passes the exact check (power_patch.exact_violations);
  5. with the rule off (ON_LINE below zero) the same array lays the two leads over each other, as it did.
    python test_array_leads.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = PP = PLK = MM = TO = None
A, B = "T_A", "T_B"
GAPS = {(frozenset((A, B)), "pad"): 0.25}


def setup():
    """Called only when run, never on import (test_netnames imports every engine script)."""
    global pcbnew, PP, PLK, MM, TO
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import power_patch as _PP
    import power_links as _PLK
    pcbnew, PP, PLK, MM, TO = _pcbnew, _PP, _PLK, _pcbnew.FromMM, _pcbnew.ToMM
    PP._RULES.clear()
    PP._RULES.update(hole_to_hole=0.25, hole_clearance=0.2, classes={"Default": 0.15}, patterns=[], cross=[])
    PP.pair_clearance = lambda a, b, vs=True: 0.15
    PP.vspace = lambda a, b, kind="outer": GAPS.get((frozenset((a, b)), kind), 0.0)
    PP.vias_tented = lambda b: True
    PLK.PS.inside_board = lambda x, y, m=0.0: True      # no outline on the test board
    PLK.ROLE = {"j": "J1"}
    PLK.LINKS = []
    PLK.ARRAYS = {"row": (A, ("j", "2"), 3, 2.5, "W", (0.8, 0.4))}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def board(tmp):
    """J1: pad 2 (net A, 1.45 x 0.6 mm at (20, 10)) between pad 1 (net B, 0.2 mm above it) and pad 3 (net B, 0.25 mm
    below it), all ending at x = 19.275 on the west."""
    b = pcbnew.NewBoard(os.path.join(tmp, "al.kicad_pcb"))
    for n in (A, B):
        b.Add(pcbnew.NETINFO_ITEM(b, n))
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference("J1")
    fp.SetPosition(pcbnew.VECTOR2I(MM(20), MM(10)))
    for num, y, h, netname in (("1", 9.2, 0.6, B), ("2", 10.0, 0.6, A), ("3", 10.7, 0.3, B)):
        p = pcbnew.PAD(fp)
        p.SetNumber(num)
        p.SetShape(pcbnew.PAD_SHAPE_RECT)
        p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        p.SetLayerSet(p.SMDMask())
        p.SetSize(pcbnew.VECTOR2I(MM(1.45), MM(h)))
        p.SetPosition(pcbnew.VECTOR2I(MM(20), MM(y)))
        p.SetNet(b.FindNet(netname))
        fp.Add(p)
    b.Add(fp)
    return b


class Wrap:
    """What place_array reads of power_links.Board."""
    def __init__(self, b):
        self.b, self.keep, self.arrays = b, [], {}

    def pad(self, role, num):
        return next(p for fp in self.b.GetFootprints() for p in fp.Pads() if p.GetNumber() == num)


def lay(tmp):
    """The array on a fresh board: (all vias laid, vias [(x, y)] nearest the pad first, leads [(start, end, width)])."""
    b = board(tmp)
    PP._PG.clear()
    full = PLK.place_array(Wrap(b), "row")
    vias = sorted(((TO(t.GetPosition().x), TO(t.GetPosition().y)) for t in b.GetTracks() if t.GetClass() == "PCB_VIA"),
                  reverse=True)
    leads = [((TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y)), TO(t.GetWidth()))
             for t in b.GetTracks() if t.GetClass() != "PCB_VIA"]
    return b, full, vias, leads


def near(p, q):
    return abs(p[0] - q[0]) < 1e-3 and abs(p[1] - q[1]) < 1e-3


def doubled(leads):
    """Pairs of leads that lie along one line over the same stretch (more than a point of it)."""
    out = []
    for i, (s0, e0, _w0) in enumerate(leads):
        dx, dy = e0[0] - s0[0], e0[1] - s0[1]
        n = (dx * dx + dy * dy) ** 0.5
        for s1, e1, _w1 in leads[i + 1:]:
            if all(abs((q[0] - s0[0]) * dy - (q[1] - s0[1]) * dx) / n < 1e-3 for q in (s1, e1)):
                a = sorted(((q[0] - s0[0]) * dx + (q[1] - s0[1]) * dy) / n for q in (s1, e1))
                if min(n, a[1]) - max(0.0, a[0]) > 1e-3:
                    out.append(((s0, e0), (s1, e1)))
    return out


def test(tmp):
    b, full, vias, leads = lay(tmp)
    row = [v for v in vias if abs(v[1] - vias[0][1]) < 1e-3] if vias else []
    check(full and len(vias) == 3 and len(row) == 2,
          f"three vias, two of them on one line from the pad ({[(round(x, 2), round(y, 2)) for x, y in vias]})")
    if len(row) != 2:
        return
    on_pad = [ld for ld in leads if 19.275 <= ld[0][0] <= 20.725 and 9.7 <= ld[0][1] <= 10.3]
    check(any(near(ld[1], row[0]) for ld in on_pad), "the lead to the nearer via of the line starts on the pad")
    check(any(near(ld[0], row[0]) and near(ld[1], row[1]) for ld in leads),
          "the lead to the further via of the line starts at the nearer via")
    check(len(leads) == 3 and all(any(near(ld[1], v) for ld in leads) for v in vias),
          f"three leads, one ending on each via ({len(leads)})")
    check(not doubled(leads), f"no two leads lie along one line over the same stretch ({doubled(leads)})")
    bad = PP.exact_violations(b, [t for t in b.GetTracks()], A, keep=[])
    check(not bad, f"every via and lead passes the exact check ({bad[:2]})")
    keep, PLK.ON_LINE = PLK.ON_LINE, -1.0
    _b, _full, vias0, leads0 = lay(tmp)
    PLK.ON_LINE = keep
    check(vias0 == vias and len(doubled(leads0)) == 1,
          f"with the rule off: the same vias, and two leads over each other ({len(doubled(leads0))} pair)")


if __name__ == "__main__":
    setup()
    test(tempfile.mkdtemp(prefix="array_leads_test_"))
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_array_leads")
    sys.exit(1 if FAILS else 0)
