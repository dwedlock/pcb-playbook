"""ref_plane's width runs (IPC check 6), on hand-made tracks (no board file): a run's length is its copper outside the
net's own on-width tracks and pads, each spot once.
  1. a 0.15 mm segment inside a 0.2 mm track of its net has no length (it narrows nothing);
  2. doubled, still none;
  3. a 1.2 mm 0.15 mm neck from a pad, doubled, is about 1.2 mm long (not 2.4), and touches the pad;
  4. a 3 mm 0.15 mm run clear of everything is about 3 mm long;
  5. a 2.5 mm 0.15 mm segment with 1.5 mm of it inside a 0.2 mm track is about 1 mm long;
  6. two 0.15 mm segments end to end are one run of their summed length.
    pcb.py <board> test test_ref_plane_runs     (ref_plane needs the board's environment: engine/run.py gives it)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                            # noqa: E402
import ref_plane as RP                                   # noqa: E402

MM, TO = pcbnew.FromMM, pcbnew.ToMM
FAILS = []
B = pcbnew.BOARD()
L = pcbnew.F_Cu


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def trk(x0, y0, x1, y1, w):
    t = pcbnew.PCB_TRACK(B)
    t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    t.SetWidth(MM(w))
    t.SetLayer(L)
    return t


def narrow(*ts):
    return [(t, L, TO(t.GetWidth()), TO((t.GetEnd() - t.GetStart()).EuclideanNorm())) for t in ts]


def cover(*ts, pad=None):
    ps = pcbnew.SHAPE_POLY_SET()
    for t in ts:
        p = pcbnew.SHAPE_POLY_SET()
        t.TransformShapeToPolygon(p, L, 0, MM(0.005), pcbnew.ERROR_INSIDE)
        ps.Append(p)
    if pad:
        x0, y0, x1, y1 = pad
        ps.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            ps.Append(MM(x), MM(y))
    ps.Simplify()
    return {L: ps}


def no_pad(_pt):
    return False


def runs(nar, cov, on_pad=no_pad):
    return [(round(ln, 3), at) for _r, ln, at in RP.width_runs(nar, cov, on_pad)]


def main():
    line = trk(0, 0, 4, 0, 0.2)
    r = runs(narrow(trk(1, 0, 2, 0, 0.15)), cover(line))
    check(len(r) == 1 and r[0][0] < 0.01, f"1: a 0.15 mm segment inside the 0.2 mm line: {r}")
    r = runs(narrow(trk(1, 0, 2, 0, 0.15), trk(1, 0, 2, 0, 0.15)), cover(line))
    check(len(r) == 1 and r[0][0] < 0.01, f"2: the same, doubled: {r}")
    pad = (-0.3, -0.3, 0.3, 0.3)

    def at_pad(pt):
        return abs(TO(pt.x)) <= 0.3 and abs(TO(pt.y)) <= 0.3
    r = runs(narrow(trk(0, 0, 1.5, 0, 0.15), trk(1.5, 0, 0, 0, 0.15)), cover(pad=pad), at_pad)
    check(len(r) == 1 and 1.1 < r[0][0] < 1.4 and r[0][1], f"3: a doubled neck from the pad, 1.2 mm outside it: {r}")
    r = runs(narrow(trk(10, 5, 13, 5, 0.15)), {})
    check(len(r) == 1 and 2.95 < r[0][0] < 3.15 and not r[0][1], f"4: a 3 mm run clear of everything: {r}")
    r = runs(narrow(trk(2.5, 0, 5.0, 0, 0.15)), cover(line))
    check(len(r) == 1 and 0.95 < r[0][0] < 1.2, f"5: 1.5 of 2.5 mm inside the line: {r}")
    r = runs(narrow(trk(10, 8, 11, 8, 0.15), trk(11, 8, 12, 9, 0.15)), {})
    check(len(r) == 1 and 2.35 < r[0][0] < 2.6, f"6: two segments end to end, 1 + 1.41 mm: {r}")
    print("test_ref_plane_runs: " + ("PASS" if not FAILS else f"FAIL ({len(FAILS)})"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
